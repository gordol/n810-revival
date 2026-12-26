/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdint.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

/* Reuse only bit-identical vertices, including material and any survey
 * anchor. Keep indices in face order for clipping and coplanar decals. */
static unsigned river_index_vertices(const float *vertices,unsigned count,const int16_t (*sites)[2],unsigned *indices){
 unsigned unique=0;
 for(unsigned i=0;i<count;i++){
  unsigned index=unique;
  for(unsigned back=1;back<=8 && back<=i;back++){
   if(!memcmp(vertices+7*i,vertices+7*(i-back),7*sizeof(float)) &&
      (!sites || !memcmp(sites[i],sites[i-back],sizeof(*sites)))){
    index=indices[i-back];break;
   }
  }
  if(index==unique)unique++;
  indices[i]=index;
 }
 return unique;
}

/* Prefix the compact city vertices with opaque indices. Transparent
 * glass and light sprites stay in order in the unindexed tail. The
 * caller has validated count <= total <= INT_MAX / stride. Never
 * allocate more scratch space than the original upload. */
static unsigned *river_pack_city(const float *mesh,unsigned count,unsigned total,unsigned *saved){
 const size_t stride=7*sizeof(float),prefix=count*sizeof(unsigned);
 *saved=0;
 if(!count)return NULL;
 unsigned *indices=malloc(total*stride);
 if(!indices)return NULL;
 unsigned unique=river_index_vertices(mesh,count,NULL,indices);
 if((count-unique)*stride<=prefix){
  free(indices);
  return NULL;
 }
 float *out=(float *)(indices+count);
 unsigned written=0;
 for(unsigned i=0;i<count;i++){
  if(indices[i]==written){
   memcpy(out+7*written,mesh+7*i,stride);
   written++;
  }
 }
 memcpy(out+7*unique,mesh+7*count,(total-count)*stride);
 *saved=count-unique;
 return indices;
}

/* Avoid submitting blocks the fragment shader would discard in full.
 * The .219 roadbed is drawn again for each overlapping aerial photo.
 * Outgoing city detail dissolves completely within 160 m. City meshes
 * have fitBaked disabled and wind displaces leaves by less than .2 m. */
static inline int river_masked_block(const float *center,const float *extent,
                                     const float *a,const float *eye){
 if(a)return fabsf(center[0]-a[0])>a[2]+extent[0]+.25f ||
             fabsf(center[2]-a[1])>a[2]+extent[2]+.25f;
 if(!eye)return 0;
 float d2=0;
 for(int i=0;i<3;i++){
  float d=fabsf(eye[i]-center[i])+extent[i];
  d2+=d*d;
 }
 return d2<158.f*158.f;
}

/* Contiguous opaque rows from the bottom of a top-down RGBA panel. */
static inline unsigned river_opaque_rows(const unsigned char *pixels,unsigned width,unsigned height){
 for(unsigned row=height;row;row--){
  const unsigned char *p=pixels+(size_t)(row-1)*width*4;
  for(unsigned x=0;x<width;x++)if(p[x*4+3]!=255)return height-row;
 }
 return height;
}

/* Test the actual single-sample raster grid, including this frame's
 * temporal jitter. A distant light smaller than a pixel still draws if it
 * can hit a sample. Rotate the entire box, then bound perspective division
 * on each side of the optical axis. Keep a tenth of a pixel for subpixel
 * snapping and numerical error, plus room for wind and survey offsets. */
struct river_raster {
 const float *rotation,*eye;
 double origin[2],scale[2];
};

static inline int river_between_samples(const struct river_raster *r,const float *center,
                                        const float *extent,float survey){
 const float *m=r->rotation;
 double x=(double)center[0]-r->eye[0],y=(double)center[1]-r->eye[1],z=(double)center[2]-r->eye[2];
 double dx=extent[0]+.2,dy=extent[1]+survey+.2,dz=extent[2]+.2;
 double depth=-(m[2]*x+m[6]*y+m[10]*z);
 double radius=fabs(m[2])*dx+fabs(m[6])*dy+fabs(m[10])*dz;
 double front=depth-radius,back=depth+radius;
 if(front<3500.)return 0;
 for(int i=0;i<2;i++){
  double c=(m[i]*x+m[i+4]*y+m[i+8]*z)*r->scale[i];
  double w=(fabs(m[i])*dx+fabs(m[i+4])*dy+fabs(m[i+8])*dz)*fabs(r->scale[i]);
  double lo=r->origin[i]+(c-w)/(c-w<0?front:back);
  double hi=r->origin[i]+(c+w)/(c+w>0?front:back);
  /* Both bounds fall between the same consecutive pixel centers. */
  if(floor(lo+.5-.1)==floor(hi+.5+.1))return 1;
 }
 return 0;
}

/* Bound a survey strip against each camera plane. Keep the full height
 * range so a ridge cannot disappear behind a low corner. Survey X samples
 * are ordered, but the cell spacing need not be uniform. */
static inline int river_grid_columns(const float planes[6][3],const float offsets[6],
                                     const float *x,unsigned cols,float y,float extent,
                                     float z0,float z1,unsigned *left,unsigned *right){
 double lo=x[0],hi=x[cols-1];
 for(int i=0;i<6;i++){
  const float *p=planes[i];
  double a=p[0],b=p[1],c=p[2];
  double support=offsets[i]+b*y+fabs(b)*extent+c*(c>0?z1:z0);
  /* Keep a rounding margin for the shader's world-to-eye subtraction. */
  support+=.05+1.e-6*(fabs(offsets[i])+fabs(a*x[0])+fabs(b*y)+fabs(c*z0));
  if(a>0.)lo=fmax(lo,-support/a);
  else if(a<0.)hi=fmin(hi,-support/a);
  else if(support<0.)return 0;
  if(lo>hi)return 0;
 }
 /* Round outwards to whole cells, retaining either side of a tie. */
 unsigned l=0,r=cols-1;
 while(r-l>1){
  unsigned m=(l+r)/2;
  if(x[m]<lo)l=m;else r=m;
 }
 *left=l;r=cols-1;
 while(r-l>1){
  unsigned m=(l+r)/2;
  if(x[m]>hi)r=m;else l=m;
 }
 *right=r;
 return 1;
}

/* A native grid has at most 249 samples per axis. Store only the visible
 * intervals between finer surveys. Each interval references the original
 * shared strip, including both end vertices, so no new GPU buffer is needed. */
struct river_span {uint8_t row,left,right;};
static inline struct river_span *river_grid_spans(const uint8_t *hidden,unsigned columns,unsigned rows,
                                                 unsigned *count,unsigned *covered){
 unsigned cells=0,runs=0;
 *count=*covered=0;
 for(unsigned z=0;z<rows-1;z++){
  const uint8_t *row=hidden+z*(columns-1);
  for(unsigned x=0;x<columns-1;x++){
   if(row[x])cells++;
   else if(!x || row[x-1])runs++;
  }
 }
 if(!cells || !runs){*covered=cells;return NULL;}
 struct river_span *spans=malloc(runs*sizeof(*spans));
 if(!spans)return NULL; /* The coverage shader can still reject overlaps. */
 for(unsigned z=0;z<rows-1;z++){
  const uint8_t *row=hidden+z*(columns-1);
  for(unsigned x=0;x<columns-1;){
   if(row[x]){x++;continue;}
   unsigned left=x;
   do{x++;}while(x<columns-1 && !row[x]);
   spans[(*count)++]=(struct river_span){z,left,x};
  }
 }
 *covered=cells;
 return spans;
}
