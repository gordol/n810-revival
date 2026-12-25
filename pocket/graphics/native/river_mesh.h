/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdint.h>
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
