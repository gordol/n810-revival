/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>

/* Reuse the NPC3 vertex streams. Build two shorter index lists once, so
 * changing detail needs neither an upload nor a second animation rig. */
/* Select a coarser mesh only once its displacement budget (30 or
 * 70 mm) projects to less than a pixel at the current focal length. */
static unsigned walker_lod(float depth,float pixels,float scale){
 float projected=pixels*scale;
 if(depth>projected*.075f)return 2;
 if(depth>projected*.033f)return 1;
 return 0;
}

/* Positions are in tenths of a millimetre. Bound displacement on every
 * walking and idle key, hence also on any linear blend of adjacent keys.
 * In particular, never weld feet that touch in the reference pose. */
static int walker_near(const int16_t *poses,unsigned nv,unsigned i,unsigned j,int limit){
 for(unsigned f=0;f<16;f++){
  const int16_t *a=poses+6*(f*nv+i),*b=poses+6*(f*nv+j);
  int sum=0;
  for(int k=0;k<3;k++){
   int d=a[k]-b[k];
   if(d>limit || d< -limit)return 0;
   sum+=d*d;
  }
  if(sum>limit*limit)return 0;
 }
 return 1;
}

static unsigned walker_indices(uint32_t *out,const uint32_t *indices,unsigned ni,
                               const float *uv,const int16_t *poses,unsigned nv,int limit){
 uint32_t *map=calloc(3*nv,sizeof(*map));
 if(!map)return 0;
 uint32_t *table=map+nv;
 for(unsigned i=0;i<nv;i++){
  const int16_t *rest=poses+6*(12*nv+i);
  unsigned cell=0;
  for(int k=0;k<3;k++)cell=cell*251u+(unsigned)(rest[k]+32768)/limit;
  /* Probe a bounded number of candidates. Retain the original vertex
   * on a miss. Never merge distinct atlas tiles or garment weights. */
  unsigned slot=cell*2654435761u%(2*nv);
  map[i]=i;
  for(unsigned probe=0;probe<8;probe++,slot=(slot+1)%(2*nv)){
   if(!table[slot]){table[slot]=i+1;break;}
   unsigned j=table[slot]-1;
   if(uv[3*i+2]!=uv[3*j+2] || floorf(4*uv[3*i])!=floorf(4*uv[3*j]) ||
      floorf(4*uv[3*i+1])!=floorf(4*uv[3*j+1]))continue;
   if(walker_near(poses,nv,i,j,limit)){map[i]=j;break;}
  }
 }
 unsigned n=0;
 for(unsigned k=0;k+2<ni;k+=3){
  unsigned a=map[indices[k]],b=map[indices[k+1]],c=map[indices[k+2]];
  if(a==b || b==c || c==a)continue;
  out[n++]=a;out[n++]=b;out[n++]=c;
 }
 free(map);
 return n;
}
