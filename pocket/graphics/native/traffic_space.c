/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Preserve the simulation's mutable 20 m cells and insertion order. Recovery
 * and lane changes can still edit a cell in Python between two queries. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <math.h>
#include <limits.h>

enum { X, Z, HEADING, LENGTH, RADIUS, LEVEL, VX, VZ, FIELDS };
typedef struct { PyObject *names[FIELDS]; } State;
typedef struct { double x,z,heading,length,radius; } Box;
typedef struct { double depth,nx,nz; } Hit;

static inline double value(State *state, PyObject *obj, int field) {
    PyObject *attr = PyObject_GetAttr(obj,state->names[field]);
    if (!attr) return -1.;
    double d = PyFloat_AsDouble(attr);
    Py_DECREF(attr);
    return d;
}

static int box(State *state, PyObject *obj, Box *b) {
    b->x=value(state,obj,X);
    b->z=value(state,obj,Z);
    b->heading=value(state,obj,HEADING);
    b->length=value(state,obj,LENGTH);
    b->radius=value(state,obj,RADIUS);
    return !PyErr_Occurred();
}

/* Separating axes, in the same tie-breaking order as vehicle_impact.contact. */
static int overlap(const Box *a,const Box *b,Hit *hit) {
    double dx=b->x-a->x,dz=b->z-a->z;
    if (hypot(dx,dz)>a->length+b->length+a->radius+b->radius) return 0;
    double sn=sin(a->heading),cs=cos(a->heading),os=sin(b->heading),oc=cos(b->heading);
    double axes[4][2]={{sn,cs},{os,oc},{cs,-sn},{oc,-os}};
    hit->depth=INFINITY;
    for (int i=0;i<4;i++) {
        double x=axes[i][0],z=axes[i][1];
        double span=fabs(x*sn+z*cs)*a->length+fabs(x*cs-z*sn)*a->radius;
        span+=fabs(x*os+z*oc)*b->length+fabs(x*oc-z*os)*b->radius;
        double offset=dx*x+dz*z,depth=span-fabs(offset);
        if (depth<=0) return 0;
        if (depth<hit->depth) {
            hit->depth=depth;
            hit->nx=offset>=0?x:-x;
            hit->nz=offset>=0?z:-z;
        }
    }
    return isfinite(hit->depth);
}

static PyObject *contact(PyObject *module, PyObject *args) {
    State *state=PyModule_GetState(module);
    PyObject *a,*b;
    Box left,right;
    Hit hit;
    if (!PyArg_ParseTuple(args,"OO",&a,&b) || !box(state,a,&left) || !box(state,b,&right)) return NULL;
    if (!overlap(&left,&right,&hit)) Py_RETURN_NONE;
    return Py_BuildValue("(ddd)",hit.depth,hit.nx,hit.nz);
}

/* A conservative broad phase shared by all substeps of the player move.
 * Only survivors need Python pairs or exact separating-axis tests. */
static PyObject *sweep(PyObject *module,PyObject *args) {
    State *state=PyModule_GetState(module);
    PyObject *player,*groups[2],*key,*other;
    Box a;
    double x,z;
    if (!PyArg_ParseTuple(args,"OddO!O!",&player,&x,&z,&PyDict_Type,&groups[0],
                          &PyDict_Type,&groups[1]) || !box(state,player,&a)) return NULL;
    double left=fmin(a.x,x),right=fmax(a.x,x),low=fmin(a.z,z),high=fmax(a.z,z);
    PyObject *result=PyList_New(0);
    if (!result) return NULL;
    for (int i=0;i<2;i++) {
        Py_ssize_t pos=0;
        while (PyDict_Next(groups[i],&pos,&key,&other)) {
            double reach=a.length+value(state,other,LENGTH)+a.radius+value(state,other,RADIUS);
            double u=value(state,other,X),v=value(state,other,Z);
            if (PyErr_Occurred()) goto error;
            if (u<left-reach || u>right+reach || v<low-reach || v>high+reach) continue;
            PyObject *pair=PyTuple_Pack(2,key,other);
            if (!pair) goto error;
            int status=PyList_Append(result,pair);
            Py_DECREF(pair);
            if (status<0) goto error;
        }
    }
    return result;
error:
    Py_DECREF(result);
    return NULL;
}

static int cell(double x,double z,int *ix,int *iz) {
    if (!(fabs(x)<INT_MAX && fabs(z)<INT_MAX)) {
        PyErr_SetString(PyExc_ValueError,"Invalid traffic position");
        return 0;
    }
    *ix=(int)floor(x/20.);
    *iz=(int)floor(z/20.);
    return 1;
}

/* Return a borrowed reference. A missing neighbour does not allocate a dict. */
static PyObject *bucket(PyObject *space,int x,int z,int create) {
    PyObject *key=PyTuple_New(2);
    if (!key) return NULL;
    PyTuple_SET_ITEM(key,0,PyLong_FromLong(x));
    PyTuple_SET_ITEM(key,1,PyLong_FromLong(z));
    if (PyErr_Occurred()) {Py_DECREF(key);return NULL;}
    PyObject *items=PyDict_GetItemWithError(space,key);
    if (!items && create && !PyErr_Occurred()) {
        items=PyDict_New();
        if (items) {
            int status=PyDict_SetItem(space,key,items);
            Py_DECREF(items);
            if (status<0) items=NULL;
        }
    }
    Py_DECREF(key);
    if (items && !PyDict_Check(items)) {
        PyErr_SetString(PyExc_TypeError,"Invalid traffic cell");
        return NULL;
    }
    return items;
}

static int insert(State *state,PyObject *space,PyObject *key,PyObject *body) {
    int x,z;
    double u=value(state,body,X),v=value(state,body,Z);
    if (PyErr_Occurred() || !cell(u,v,&x,&z)) return 0;
    PyObject *items=bucket(space,x,z,1);
    return items && PyDict_SetItem(items,key,body)==0;
}

static PyObject *index_bodies(PyObject *module, PyObject *bodies) {
    if (!PyDict_Check(bodies)) return PyErr_Format(PyExc_TypeError,"Expected traffic bodies");
    PyObject *space=PyDict_New(),*key,*body;
    if (!space) return NULL;
    Py_ssize_t pos=0;
    while (PyDict_Next(bodies,&pos,&key,&body)) {
        if (!insert(PyModule_GetState(module),space,key,body)) {
            Py_DECREF(space);
            return NULL;
        }
    }
    return space;
}

static PyObject *reserve(PyObject *module,PyObject *args) {
    PyObject *space,*key,*body;
    if (!PyArg_ParseTuple(args,"O!OO",&PyDict_Type,&space,&key,&body) ||
        !insert(PyModule_GetState(module),space,key,body)) return NULL;
    Py_RETURN_NONE;
}

static PyObject *query(PyObject *module,PyObject *args,int crossing) {
    State *state=PyModule_GetState(module);
    PyObject *space,*key,*body;
    Box self={0},other;
    double level,speed=0,clearance=0;
    if (crossing) {
        if (!PyArg_ParseTuple(args,"O!Oddddddd",&PyDict_Type,&space,&key,&self.x,&self.z,
                              &level,&self.heading,&speed,&self.length,&clearance)) return NULL;
    } else {
        if (!PyArg_ParseTuple(args,"O!OO",&PyDict_Type,&space,&key,&body) || !box(state,body,&self)) return NULL;
        level=value(state,body,LEVEL);
        if (PyErr_Occurred()) return NULL;
    }
    int ix,iz;
    if (!cell(self.x,self.z,&ix,&iz)) return NULL;
    double sn=sin(self.heading),cs=cos(self.heading);
    for (int u=ix-1;u<=ix+1;u++) for (int v=iz-1;v<=iz+1;v++) {
        PyObject *items=bucket(space,u,v,0);
        if (!items) {
            if (PyErr_Occurred()) return NULL;
            continue;
        }
        PyObject *peer,*obj;
        Py_ssize_t pos=0;
        while (PyDict_Next(items,&pos,&peer,&obj)) {
            int same=PyObject_RichCompareBool(peer,key,Py_EQ);
            if (same<0) return NULL;
            if (same) continue;
            double diff=fabs(level-value(state,obj,LEVEL));
            if (PyErr_Occurred()) return NULL;
            if (!crossing) {
                if (diff>=2.7) continue;
                if (!box(state,obj,&other)) return NULL;
                Hit hit;
                if (overlap(&self,&other,&hit))
                    return Py_BuildValue("(OO(ddd))",peer,obj,hit.depth,hit.nx,hit.nz);
                continue;
            }
            if (diff>2.7) continue;
            double angle=value(state,obj,HEADING);
            if (PyErr_Occurred()) return NULL;
            double os=sin(angle),oc=cos(angle),det=sn*oc-cs*os;
            if (fabs(det)<.45) continue;
            double dx=value(state,obj,X)-self.x,dz=value(state,obj,Z)-self.z;
            double margin=self.length+value(state,obj,RADIUS)+1.,length=value(state,obj,LENGTH);
            if (PyErr_Occurred()) return NULL;
            double ahead=(dx*oc-dz*os)/det,approach=(dx*cs-dz*sn)/det;
            if (!(margin-.2<ahead && ahead<22 && -length-1<approach && approach<22)) continue;
            if (fabs(approach)>=length+1.) {
                double pace=hypot(value(state,obj,VX),value(state,obj,VZ));
                if (PyErr_Occurred()) return NULL;
                if (pace<=.35) continue;
                double lead=ahead/fmax(1.,speed)-approach/pace;
                if (lead<-.25) continue;
                if (lead<=.25 && PyTuple_Check(peer) && PyTuple_Size(peer)>0 && PyLong_Check(PyTuple_GetItem(peer,0))) {
                    int yields=PyObject_RichCompareBool(key,peer,Py_LT);
                    if (yields<0) return NULL;
                    if (yields) continue;
                }
            }
            clearance=fmin(clearance,ahead-margin);
        }
    }
    if (crossing) return PyFloat_FromDouble(clearance);
    Py_RETURN_NONE;
}

/* Finished wall bins contain immutable numeric edges. For sloping triangles,
 * clip the nearest point to the interval occupied at the probe height. */
static PyObject *wall_contact(PyObject *module,PyObject *args) {
    (void)module;
    PyObject *walls;
    double x,z,y,radius;
    if (!PyArg_ParseTuple(args,"O!dddd",&PyTuple_Type,&walls,&x,&z,&y,&radius)) return NULL;
    for (Py_ssize_t i=0;i<PyTuple_GET_SIZE(walls);i++) {
        PyObject *edge=PyTuple_GET_ITEM(walls,i);
        if (!PyTuple_Check(edge) || (PyTuple_GET_SIZE(edge)!=6 && PyTuple_GET_SIZE(edge)!=9))
            return PyErr_Format(PyExc_ValueError,"Invalid wall edge");
        double e[9];
        for (Py_ssize_t j=0;j<PyTuple_GET_SIZE(edge);j++) {
            e[j]=PyFloat_AsDouble(PyTuple_GET_ITEM(edge,j));
            if (PyErr_Occurred()) return NULL;
        }
        if (y<e[4]-.1 || y>e[5]+.1) continue;
        double u=x-e[0],v=z-e[1],dx=e[2],dz=e[3];
        double t=fmax(0.,fmin(1.,(u*dx+v*dz)/fmax(.0001,dx*dx+dz*dz)));
        double nx=u-t*dx,nz=v-t*dz,d=hypot(nx,nz);
        if (d>=radius) continue;
        if (PyTuple_GET_SIZE(edge)==9) {
            int below=y<e[6]+t*(e[8]-e[6])-.1;
            if (below || y>e[7]+t*(e[8]-e[7])+.1) {
                double start=below?e[6]:e[7];
                if (start==e[8]) continue;
                t=((below?y+.1:y-.1)-start)/(e[8]-start);
                if (t<0 || t>1) continue;
                nx=u-t*dx;nz=v-t*dz;d=hypot(nx,nz);
            }
        }
        if (d>.00001 && d<radius) return Py_BuildValue("(dd)",nx/d,nz/d);
    }
    Py_RETURN_NONE;
}

static PyObject *obstruction(PyObject *m,PyObject *a) {return query(m,a,0);}
static PyObject *clearance(PyObject *m,PyObject *a) {return query(m,a,1);}
/* Streamed meshes have no per-building survey anchors. Build the same
 * wall and surface bins as StreetObstacles while the simulation runs.
 * Keep records packed until a query actually visits a cell. */
typedef struct {
    int x,z,layer,order;
    double row[11]; /* number of fields, followed by up to ten coordinates */
} Face;
typedef struct { Face *rows; int count,capacity; } FaceList;

static int compare_faces(const void *a,const void *b) {
    const Face *p=a,*q=b;
    if (p->layer!=q->layer) return p->layer-q->layer;
    if (p->x!=q->x) return p->x-q->x;
    if (p->z!=q->z) return p->z-q->z;
    return p->order-q->order;
}

static int insert_face(FaceList *list,int layer,const double *values,int n,
                       double x0,double z0,double x1,double z1) {
    double pad=layer?0.:1.4,step=layer?32.:16.;
    int left=(int)floor((x0-pad)/step),right=(int)floor((x1+pad)/step);
    int bottom=(int)floor((z0-pad)/step),top=(int)floor((z1+pad)/step);
    /* Unusually large faces use the general path. */
    if (right-left>128 || top-bottom>128) return 0;
    for (int x=left;x<=right;x++) for (int z=bottom;z<=top;z++) {
        if (list->count==list->capacity) {
            if (list->capacity>=524288) return 0;
            int size=list->capacity?list->capacity*2:4096;
            Face *next=realloc(list->rows,(size_t)size*sizeof(Face));
            if (!next) return 0;
            list->capacity=size;list->rows=next;
        }
        Face *f=list->rows+list->count;
        *f=(Face){.x=x,.z=z,.layer=layer,.order=list->count++};
        f->row[0]=n;
        memcpy(f->row+1,values,n*sizeof(double));
    }
    return 1;
}

static int insert_wall(FaceList *list,const double *wall,int n) {
    double a=wall[0],b=wall[1],c=wall[2],d=wall[3];
    double edge[]={a,b,c-a,d-b,wall[4],wall[5],wall[6],wall[7],wall[8]};
    return insert_face(list,0,edge,n,fmin(a,c),fmin(b,d),fmax(a,c),fmax(b,d));
}

static int mesh_faces(FaceList *list,const char *mesh,Py_ssize_t bytes,double roof,double snow) {
    double last[9];
    int pending=0;
    float p[21];
    for (Py_ssize_t i=0;i<bytes;i+=sizeof(p)) {
        memcpy(p,mesh+i,sizeof(p));
        for (int j=0;j<21;j+=7) for (int k=0;k<3;k++)
            if (!(fabs(p[j+k])<1e8)) return 0;
        double a=p[0],ay=p[1],b=p[2],m=p[6],c=p[7],by=p[8],d=p[9],e=p[14],cy=p[15],f=p[16];
        double low=fmin(ay,fmin(by,cy)),high=fmax(ay,fmax(by,cy));
        /* For binary32 materials these open intervals match round(m,3). */
        int paved=fabs(m-.191)<.0005 || fabs(m-.249)<.0005 || fabs(m-.260)<.0005 || fabs(m-.521)<.0005;
        if (paved || (high-low<.005 && m==0.) || fabs(m-roof)<1e-7 || fabs(m-snow)<1e-7) {
            double dx=c-a,dz=d-b,ex=e-a,ez=f-b,det=dx*ez-dz*ex;
            if (fabs(det)>.01 && fmax(fmax(fabs(dx),fabs(dz)),fmax(fabs(ex),fabs(ez)))<1000.) {
                double row[]={a,b,dx,dz,ex,ez,det,ay,by-ay,cy-ay};
                if (!insert_face(list,paved?2:1,row,10,fmin(a,fmin(c,e)),fmin(b,fmin(d,f)),
                                 fmax(a,fmax(c,e)),fmax(b,fmax(d,f)))) return 0;
            }
        }
        if (high-low<.65) continue;
        double near_low,near_high,far;
        if (fabs(a-c)+fabs(b-d)<.35 && fabs(ay-by)>.6) {
            near_low=fmin(ay,by);near_high=fmax(ay,by);far=cy;c=e;d=f;
        } else if (fabs(a-e)+fabs(b-f)<.35 && fabs(ay-cy)>.6) {
            near_low=fmin(ay,cy);near_high=fmax(ay,cy);far=by;
        } else if (fabs(c-e)+fabs(d-f)<.35 && fabs(by-cy)>.6) {
            near_low=fmin(by,cy);near_high=fmax(by,cy);far=ay;
            double x=a,z=b;a=c;b=d;c=x;d=z;
        } else continue;
        double wall[]={a,b,c,d,low,high,near_low,near_high,far};
        if (pending) {
            if (last[0]==c && last[1]==d && last[2]==a && last[3]==b &&
                last[6]==near_low && last[7]==near_high &&
                ((last[8]==near_low && far==near_high) || (last[8]==near_high && far==near_low))) {
                if (!insert_wall(list,wall,6)) return 0;
                pending=0;continue;
            }
            if (!insert_wall(list,last,9)) return 0;
        }
        memcpy(last,wall,sizeof(last));pending=1;
    }
    return !pending || insert_wall(list,last,9);
}

static PyObject *stream_bins(PyObject *module,PyObject *args) {
    (void)module;
    const char *data;
    Py_ssize_t bytes;
    double roof,snow;
    if (!PyArg_ParseTuple(args,"y#dd",&data,&bytes,&roof,&snow)) return NULL;
    if (bytes%(21*sizeof(float))) return PyErr_Format(PyExc_ValueError,"Incomplete triangle");
    FaceList list={0};
    int ok;
    Py_BEGIN_ALLOW_THREADS
    ok=mesh_faces(&list,data,bytes,roof,snow);
    if (ok && list.count) qsort(list.rows,list.count,sizeof(Face),compare_faces);
    Py_END_ALLOW_THREADS
    if (!ok) {free(list.rows);Py_RETURN_NONE;}
    PyObject *result=Py_BuildValue("({}{}{})");
    for (int i=0;result && i<list.count;) {
        Face *first=list.rows+i;
        int end=i+1;
        while (end<list.count && list.rows[end].layer==first->layer &&
               list.rows[end].x==first->x && list.rows[end].z==first->z) end++;
        PyObject *blob=PyBytes_FromStringAndSize(NULL,(end-i)*sizeof(first->row));
        if (!blob) {Py_CLEAR(result);break;}
        for (int j=i;j<end;j++)
            memcpy(PyBytes_AS_STRING(blob)+(j-i)*sizeof(first->row),list.rows[j].row,sizeof(first->row));
        PyObject *key=Py_BuildValue("(ii)",first->x,first->z);
        if (!key || PyDict_SetItem(PyTuple_GET_ITEM(result,first->layer),key,blob)<0) Py_CLEAR(result);
        Py_XDECREF(key);Py_DECREF(blob);
        i=end;
    }
    free(list.rows);
    return result;
}

/* Query the packed roof or pavement bin in place. It is a sequence of
 * fixed-width records from stream_bins, possibly unaligned. Match the Python
 * edge tolerance and layering rules, including slabs below an overpass. */
static PyObject *packed_surface(PyObject *module,PyObject *args) {
    (void)module;
    const char *data;
    Py_ssize_t bytes;
    double x,z,top,ceiling;
    if (!PyArg_ParseTuple(args,"y#dddd",&data,&bytes,&x,&z,&top,&ceiling)) return NULL;
    Face face;
    double *row=face.row;
    if (bytes%sizeof(face.row)) return PyErr_Format(PyExc_ValueError,"Incomplete surface record");
    for (Py_ssize_t i=0;i<bytes;i+=sizeof(face.row)) {
        memcpy(row,data+i,sizeof(face.row));
        if (row[0]!=10. || row[7]==0.) return PyErr_Format(PyExc_ValueError,"Invalid surface triangle");
        double dx=x-row[1],dz=z-row[2];
        double u=(dx*row[6]-dz*row[5])/row[7];
        if (u < -1e-7) continue;
        double v=(row[3]*dz-row[4]*dx)/row[7];
        if (v>=-1e-7 && u+v<=1.0000001) {
            double height=row[8]+row[9]*u+row[10]*v;
            if (height<=ceiling && height>top) top=height;
        }
    }
    return PyFloat_FromDouble(top);
}

/* Common untapered path of traffic.point. Read immutable numeric tuples
 * only, so conversion cannot run Python code and mutate the span list. */
static double coord(PyObject *span,int k){
    PyObject *v=PyTuple_GET_ITEM(span,k);
    if(PyFloat_CheckExact(v))return PyFloat_AS_DOUBLE(v);
    if(PyLong_CheckExact(v))return PyLong_AsDouble(v);
    PyErr_SetString(PyExc_TypeError,"expected numeric road coordinate");
    return 0.;
}

static double turn_tangent(PyObject *other,double dx,double dz){
    if(!other)return 0.;
    double ex=coord(other,2),ez=coord(other,3);
    return (ex*dz-ez*dx)/fmax(.35,1.+dx*ex+dz*ez);
}

static PyObject *lane_point(PyObject *module,PyObject *args){
    (void)module;
    PyObject *spans;
    Py_ssize_t i;
    double end,at,lane;
    if(!PyArg_ParseTuple(args,"O!nddd",&PyList_Type,&spans,&i,&end,&at,&lane))return NULL;
    Py_ssize_t n=PyList_GET_SIZE(spans);
    if(i<0 || i>=n)return PyErr_Format(PyExc_IndexError,"invalid road span");
    for(Py_ssize_t j=i?i-1:i;j<n && j<=i+1;j++){
        PyObject *p=PyList_GET_ITEM(spans,j);
        if(!PyTuple_Check(p) || PyTuple_GET_SIZE(p)!=7)
            return PyErr_Format(PyExc_ValueError,"invalid road geometry");
    }
    PyObject *s=PyList_GET_ITEM(spans,i);
    PyObject *prev=i?PyList_GET_ITEM(spans,i-1):NULL;
    PyObject *next=i+1<n?PyList_GET_ITEM(spans,i+1):NULL;
    double x=coord(s,0),z=coord(s,1),dx=coord(s,2),dz=coord(s,3);
    double start=coord(s,4),count=coord(s,5),length=end-start,d=at-start;
    if(PyErr_Occurred())return NULL;
    if(!(length>0.))return PyErr_Format(PyExc_ValueError,"empty road span");
    if(count==1.)lane=0.;
    else if(count>0.){
        double outer=(count-1.)*1.8;
        lane=fmax(-outer,fmin(outer,lane+outer-1.8));
        double after=next?coord(next,5):0.;
        if(after>0. && after<count && dx*coord(next,2)+dz*coord(next,3)>.94){
            double t=fmax(0.,1.-(end-at)/fmin(45.,length));
            double last=outer-3.6*(after-1.);
            double through=fmax(0.,fmin(1.,1.+(lane-last)/3.6));
            lane+=through*(after-count)*1.8*t*t*(3.-2.*t);
        }
    }
    if(lane!=0.){
        double t=fmax(0.,fmin(1.,d/length));
        d+=-lane*turn_tangent(prev,dx,dz)*(1.-t)-lane*turn_tangent(next,dx,dz)*t;
    }
    if(PyErr_Occurred())return NULL;
    return Py_BuildValue("(ddd)",x+dx*d+dz*lane,z+dz*d-dx*lane,atan2(dx,dz));
}

static PyMethodDef methods[]={
    {"lane_point",lane_point,METH_VARARGS,NULL},
    {"packed_surface",packed_surface,METH_VARARGS,NULL},
    {"stream_bins",stream_bins,METH_VARARGS,NULL},
    {"wall_contact",wall_contact,METH_VARARGS,NULL},
    {"sweep",sweep,METH_VARARGS,NULL},
    {"contact",contact,METH_VARARGS,NULL}, {"index_bodies",index_bodies,METH_O,NULL},
    {"reserve",reserve,METH_VARARGS,NULL}, {"obstruction",obstruction,METH_VARARGS,NULL},
    {"clearance",clearance,METH_VARARGS,NULL}, {NULL,NULL,0,NULL}
};
static int clear(PyObject *m) {
    State *state=PyModule_GetState(m);
    for (int i=0;i<FIELDS;i++) Py_CLEAR(state->names[i]);
    return 0;
}
static void release(void *m) {clear(m);}
static struct PyModuleDef module={
    PyModuleDef_HEAD_INIT,"_traffic_space",NULL,sizeof(State),methods,NULL,NULL,clear,release
};
PyMODINIT_FUNC PyInit__traffic_space(void) {
    const char *names[]={"x","z","heading","length","radius","elevation","vx","vz"};
    PyObject *m=PyModule_Create(&module);
    if (!m) return NULL;
    State *state=PyModule_GetState(m);
    for (int i=0;i<FIELDS;i++) {
        state->names[i]=PyUnicode_InternFromString(names[i]);
        if (!state->names[i]) {Py_DECREF(m);return NULL;}
    }
    return m;
}
