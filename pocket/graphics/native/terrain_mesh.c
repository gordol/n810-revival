/* SPDX-License-Identifier: GPL-2.0-or-later */
/* CPU-only scenery jobs. The caller owns all buffers, including the DEM
 * snapshot. Keep double precision through clipping, even on ARM. */
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#if defined(__clang__)
#pragma clang fp contract(off)
#elif defined(__GNUC__)
#pragma GCC optimize ("fp-contract=off")
#endif

typedef struct {
    int nx, nz;
    double x, z, dx, dz;
    const double *y;
    size_t count;
} Grid;

static int valid(const Grid *g) {
    return g && g->y && g->nx >= 2 && g->nz >= 2 &&
        g->nx <= 65536 && g->nz <= 65536 &&
        g->count <= SIZE_MAX / sizeof(double) && g->count / g->nx == (size_t)g->nz &&
        g->count % g->nx == 0 && isfinite(g->x) && isfinite(g->z) &&
        isfinite(g->dx) && isfinite(g->dz) && g->dx > 0 && g->dz > 0;
}

static void vertex(const Grid *g, const double *raw, const double *palette,
                   int i, int j, float *out) {
    size_t k = (size_t)j * g->nx + i;
    double dx = (g->y[k + (i+1 < g->nx)] - g->y[k - (i > 0)]) / (2*g->dx);
    double dz = (g->y[j+1 < g->nz ? k+g->nx : k] - g->y[j ? k-g->nx : k]) / (2*g->dz);
    double shade = fmax(.45, fmin(1.2, .88 + .52 * (dx - dz)));
    const double *color = palette + (raw[k] <= 0 ? 0 : g->y[k] > 2400 ? 4 : 8);
    out[0] = g->x + i*g->dx;
    out[1] = g->y[k];
    out[2] = g->z + j*g->dz;
    for (int c = 0; c < 3; ++c) out[c+3] = color[c]*shade;
    out[6] = color[3];
}

/* Match terrain_grid_mesh's 8x8 culling groups without a whole second
 * grid of vertices. Indexed photo tiles use row-major order instead. */
int pocket_terrain_mesh(const Grid *g, const double *raw, const double *palette,
                        int indexed, float *out, size_t capacity) {
    if (!valid(g) || !raw || !palette || !out || capacity > SIZE_MAX/sizeof(float)) return 0;
    if (indexed) {
        if (capacity/7 < g->count) return 0;
        for (int j = 0; j < g->nz; ++j)
            for (int i = 0; i < g->nx; ++i, out += 7) vertex(g, raw, palette, i, j, out);
        return 1;
    }
    if (capacity/42 < (size_t)(g->nx-1)*(g->nz-1)) return 0;
    for (int z = 0; z < g->nz-1; z += 8) {
        int h = g->nz-1-z < 8 ? g->nz-1-z : 8;
        for (int x = 0; x < g->nx-1; x += 8) {
            int w = g->nx-1-x < 8 ? g->nx-1-x : 8;
            float tile[9][9][7];
            for (int j = 0; j <= h; ++j)
                for (int i = 0; i <= w; ++i)
                    vertex(g, raw, palette, x+i, z+j, tile[j][i]);
            for (int j = 0; j < h; ++j) {
                for (int i = 0; i < w; ++i, out += 42) {
                    memcpy(out, tile[j][i], 7*sizeof(float));
                    memcpy(out+7, tile[j+1][i], 7*sizeof(float));
                    memcpy(out+14, tile[j][i+1], 7*sizeof(float));
                    memcpy(out+21, tile[j][i+1], 7*sizeof(float));
                    memcpy(out+28, tile[j+1][i], 7*sizeof(float));
                    memcpy(out+35, tile[j+1][i+1], 7*sizeof(float));
                }
            }
        }
    }
    return 1;
}

typedef struct { double x, z; } Point;
/* A clipped quad normally has at most ten corners. Fall back on overflow,
 * including degenerate cuts with repeated vertices on the boundary. */
enum { CORNERS = 16 };
typedef struct { int n; Point p[CORNERS]; } Polygon;
typedef struct {
    const Grid *grid;
    float *out;
    int used, capacity;
    const double *style;
    Point center, normal;
} Writer;

static int append(Polygon *poly, Point point) {
    if (poly->n == CORNERS) return 0;
    poly->p[poly->n++] = point;
    return 1;
}

static int split(const Polygon *poly, double a, double b, double line,
                 Polygon *lo, Polygon *hi) {
    lo->n = hi->n = 0;
    for (int i = 0; i < poly->n; ++i) {
        Point p = poly->p[i], q = poly->p[(i+1)%poly->n];
        double d = a*p.x + b*p.z - line, e = a*q.x + b*q.z - line;
        if (d <= 0 && !append(lo, p)) return 0;
        if (d >= 0 && !append(hi, p)) return 0;
        if (d*e < 0) {
            double f = d/(d-e);
            Point cut = {p.x + f*(q.x-p.x), p.z + f*(q.z-p.z)};
            if (!append(lo, cut) || !append(hi, cut)) return 0;
        }
    }
    return 1;
}

/* Same diagonal, clamping and interpolation as elevation.triangle_height. */
static double height(const Grid *g, Point p) {
    double x = fmax(0, fmin(g->nx-1, (p.x-g->x)/g->dx));
    double z = fmax(0, fmin(g->nz-1, (p.z-g->z)/g->dz));
    int i = x < g->nx-1 ? (int)x : g->nx-2;
    int j = z < g->nz-1 ? (int)z : g->nz-2;
    double u = x-i, v = z-j;
    const double *y = g->y + (size_t)j*g->nx + i;
    double a = y[0], b = y[1], c = y[g->nx], d = y[g->nx+1];
    if (u+v <= 1) return a + (b-a)*u + (c-a)*v;
    return d + (c-d)*(1-u) + (b-d)*(1-v);
}

static int emit(Writer *w, const Polygon *poly) {
    if (poly->n < 3) return 1;
    if ((poly->n-2)*21 > w->capacity-w->used) return 0;
    float corner[CORNERS][7];
    for (int i = 0; i < poly->n; ++i) {
        Point p = poly->p[i];
        corner[i][0] = p.x;
        corner[i][1] = height(w->grid, p) + w->style[4];
        corner[i][2] = p.z;
        for (int c = 0; c < 4; ++c) corner[i][3+c] = w->style[c];
        if (w->style[3] == .013)
            corner[i][3] = .5 + (p.x-w->center.x)*w->normal.x + (p.z-w->center.z)*w->normal.z;
        if (i < 2) continue;
        memcpy(w->out+w->used, corner[0], sizeof corner[0]);
        memcpy(w->out+w->used+7, corner[i-1], sizeof corner[0]);
        memcpy(w->out+w->used+14, corner[i], sizeof corner[0]);
        w->used += 21;
    }
    return 1;
}

/* Depth-first traversal preserves grid_pavement's strip order with just
 * three levels of scratch space, regardless of the length of a road. */
static int strips(Writer *w, const Polygon *poly, int axis) {
    if (axis == 3) return emit(w, poly);
    const Grid *g = w->grid;
    double a = axis == 1 ? 0 : 1/g->dx, b = axis == 0 ? 0 : 1/g->dz;
    double origin = (axis == 1 ? 0 : g->x/g->dx) + (axis == 0 ? 0 : g->z/g->dz);
    double first = INFINITY, last = -INFINITY;
    for (int i = 0; i < poly->n; ++i) {
        double v = a*poly->p[i].x + b*poly->p[i].z - origin;
        if (!isfinite(v) || fabs(v) > 1e9) return 0;
        if (v < first) first = v;
        if (v > last) last = v;
    }
    Polygon rest = *poly, lo, hi;
    for (int k = (int)floor(first)+1; k < ceil(last); ++k) {
        if (!split(&rest, a, b, origin+k, &lo, &hi)) return 0;
        if (lo.n >= 3 && !strips(w, &lo, axis+1)) return 0;
        if (hi.n < 3) return 1;
        rest = hi;
    }
    return strips(w, &rest, axis+1);
}

static int planar(const Grid *g, int x, int z, int r, int t) {
    const double *base = g->y + (size_t)z*g->nx + x;
    double dx = (base[r-x]-*base)/(r-x);
    double dz = (base[(size_t)(t-z)*g->nx]-*base)/(t-z);
    for (int j = z; j <= t; ++j) {
        double start = *base + dz*(j-z);
        const double *row = g->y + (size_t)j*g->nx;
        for (int i = x; i <= r; ++i)
            if (fabs(row[i]-(start+dx*(i-x))) > .004) return 0;
    }
    return 1;
}

/* SurveyWindow bisects non-planar rectangles down to a single DEM cell. */
static int survey(Writer *w, const Polygon *poly, int x, int z, int r, int t) {
    if (poly->n < 3) return 1;
    const Grid *g = w->grid;
    if (planar(g, x, z, r, t)) return emit(w, poly);
    Polygon lo, hi;
    if (r-x >= t-z && r-x > 1) {
        int m = x+(r-x)/2;
        return split(poly, 1, 0, g->x+m*g->dx, &lo, &hi) &&
            survey(w, &lo, x, z, m, t) && survey(w, &hi, m, z, r, t);
    }
    if (t-z > 1) {
        int m = z+(t-z)/2;
        return split(poly, 0, 1, g->z+m*g->dz, &lo, &hi) &&
            survey(w, &lo, x, z, r, m) && survey(w, &hi, x, m, r, t);
    }
    return split(poly, 1/g->dx, 1/g->dz, x+z+1+g->x/g->dx+g->z/g->dz, &lo, &hi) &&
        emit(w, &lo) && emit(w, &hi);
}

/* Records are [corner count, style index, x0, z0, ...]. A negative return
 * discards the entire scratch buffer. Never publish partial geometry. */
int pocket_road_mesh(const Grid *g, int adaptive, const double *data, size_t length,
                     const double *styles, float *out, int capacity) {
    if (!valid(g) || !data || !styles || !out || capacity < 0 ||
        length > SIZE_MAX/sizeof(double) || (size_t)capacity > SIZE_MAX/sizeof(float)) return -1;
    Writer w = {.grid=g, .out=out, .capacity=capacity};
    size_t k = 0;
    while (k < length) {
        if (length-k < 2) return -1;
        double n = data[k++], style = data[k++];
        if ((n != 3 && n != 4) || (style != 0 && style != 1 && style != 2)) return -1;
        Polygon poly = {.n = (int)n};
        if (length-k < 2*n) return -1;
        w.style = styles + 5*(int)style;
        double x = INFINITY, z = INFINITY, r = -INFINITY, t = -INFINITY;
        for (int i = 0; i < poly.n; ++i) {
            double u = data[k++], v = data[k++];
            if (!isfinite(u) || !isfinite(v)) return -1;
            poly.p[i] = (Point){u, v};
            if (u < x) x = u;
            if (v < z) z = v;
            if (u > r) r = u;
            if (v > t) t = v;
        }
        /* Flight paint quads run along one edge and back along the other.
         * Keep the original centre line through every DEM subdivision. */
        if (w.style[3] == .013) {
            if (poly.n != 4) return -1;
            const Point *p = poly.p;
            w.center = (Point){(p[0].x+p[3].x)*.5, (p[0].z+p[3].z)*.5};
            double dx = (p[1].x+p[2].x)*.5-w.center.x, dz = (p[1].z+p[2].z)*.5-w.center.z;
            double length = fmax(1.e-8, sqrt(dx*dx+dz*dz));
            w.normal = (Point){-dz/length, dx/length};
        }
        x = floor((x-g->x)/g->dx);
        z = floor((z-g->z)/g->dz);
        r = ceil((r-g->x)/g->dx);
        t = ceil((t-g->z)/g->dz);
        if (!(r-x <= 4096 && t-z <= 4096)) return -1;
        if (adaptive && x >= 0 && z >= 0 && x < r && z < t && r < g->nx && t < g->nz) {
            if (!survey(&w, &poly, (int)x, (int)z, (int)r, (int)t)) return -1;
        } else if (!strips(&w, &poly, 0)) return -1;
    }
    return w.used;
}
