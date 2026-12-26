# SPDX-License-Identifier: GPL-2.0-or-later
"""Check native tile layout and draw instrumentation without needing a GL context."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest


class RiverMeshTests(unittest.TestCase):
    def run_native(self, source):
        cc = shlex.split(os.environ.get('CC', 'cc'))
        if not shutil.which(cc[0]):
            self.skipTest('Requires a host C compiler')
        native = Path(__file__).resolve().parents[1]/'graphics'/'native'
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp)/'mesh'
            subprocess.run([*cc, '-std=c99', '-Wall', '-Wextra', '-Werror', '-O2',
                            '-I', str(native), '-x', 'c', '-', '-o', str(exe), '-lm'], input=source, text=True, check=True)
            subprocess.run([str(exe)], check=True)

    def test_timer_never_reads_busy_queries(self):
        self.run_native(r"""#include <assert.h>
#include <string.h>
#include <stdint.h>
typedef unsigned GLuint,GLenum;
typedef int GLint;
typedef unsigned char GLubyte;
typedef uint64_t Uint64;
#define APIENTRY
enum {GL_RENDERER,GL_QUERY_RESULT_AVAILABLE,GL_QUERY_COUNTER_BITS,GL_QUERY_RESULT};
static int enabled,available,busy,starts,ends,reads,closed;
static void result(GLuint q,GLenum type,Uint64 *v){assert(available && type==GL_QUERY_RESULT);*v=q*1000000;reads++;}
static const GLubyte *glGetString(int x){assert(x==GL_RENDERER);return (const GLubyte*)"Fake";}
static int SDL_GL_ExtensionSupported(const char *name){return enabled && strstr(name,enabled==1?"ARB":"EXT");}
static void *SDL_GL_GetProcAddress(const char *name){assert(enabled==1||strstr(name,"EXT"));return result;}
static void glGetQueryiv(int t,int p,GLint *v){assert(t==0x88BF && p==GL_QUERY_COUNTER_BITS);*v=64;}
static void glGenQueries(int n,GLuint *q){for(int i=0;i<n;i++)q[i]=i+1;}
static void glGetQueryObjectuiv(GLuint q,int p,GLuint *v){assert(p==GL_QUERY_RESULT_AVAILABLE&&q>0);*v=available;}
static void glBeginQuery(int t,GLuint q){assert(t==0x88BF&&q&&!busy);busy=1;starts++;}
static void glEndQuery(int t){assert(t==0x88BF&&busy);busy=0;ends++;}
static void glDeleteQueries(int n,GLuint *p){assert(n==8&&p[0]==1);closed++;}
#include "river_timer.h"
int main(void){
 struct river_timer t={0};
 river_timer_begin(&t);river_timer_end(&t);assert(!t.checked);
 t.requested=1;river_timer_begin(&t);river_timer_end(&t);assert(!t.active&&!t.result);
 river_timer_close(&t);assert(!closed);
 for(enabled=1;enabled<=2;enabled++){
  t.requested=1;available=starts=ends=reads=0;
  for(int i=0;i<16;i++){river_timer_begin(&t);river_timer_end(&t);}
  assert(!reads&&t.skipped==8&&t.pending==8&&starts==ends&&starts==8);
  available=1;river_timer_begin(&t);river_timer_end(&t);
  assert(reads==8&&t.ready==8&&t.ns[7]==8000000&&t.pending==1);
  for(int i=0;i<25;i++){river_timer_begin(&t);river_timer_end(&t);assert(t.ready==1&&t.ns[0]==(unsigned)(i%8+1)*1000000);}
  t.profiling=1;
  for(unsigned i=0;i<3*RIVER_PASS_COUNT;i++){
   int previous=starts;
   river_timer_begin(&t);
   assert(t.ready==1 && t.completed[0]==(i?((i-1)%RIVER_PASS_COUNT):0));
   for(unsigned pass=1;pass<=RIVER_PASS_COUNT;pass++){
    river_timer_pass(&t,pass);
    assert(busy==(t.selected==RIVER_FRAME||t.selected==pass));
   }
   river_timer_end(&t);
   assert(!busy && starts==previous+1 && ends==starts);
  }
  available=0;
  for(int i=0;i<15;i++){
   river_timer_begin(&t);
   for(unsigned pass=1;pass<=RIVER_PASS_COUNT;pass++)river_timer_pass(&t,pass);
   river_timer_end(&t);
  }
  assert(t.pending==8 && t.skipped==16 && !busy);
  river_timer_close(&t);assert(!t.pending&&closed==enabled);
 }
}
""")

    def test_grid_clipping_and_indexed_tile_layout(self):
        self.run_native(r"""
#include <assert.h>
#include "river_mesh.h"

/* Check exact coverage when a finer survey splits rows into disjoint
 * strips, including rows with more total runs than one draw batch. */
static void cut_grid(void){
 enum { width=249,height=249,cells=(width-1)*(height-1) };
 uint8_t hidden[cells],seen[cells];
 for(int mode=0;mode<5;mode++){
  unsigned expected=0,count=0,covered=0;
  for(int i=0;i<cells;i++){
   hidden[i]=mode==0?0:mode==1?1:mode==2?i%2:mode==3?i<cells-1:rand()%2;
   expected+=hidden[i];
  }
  struct river_span *spans=river_grid_spans(hidden,width,height,&count,&covered);
  assert(covered==expected);
  if(mode<2){assert(!count && !spans);continue;}
  assert(spans && count);
  memset(seen,0,sizeof(seen));
  for(unsigned i=0;i<count;i++){
   struct river_span r=spans[i];
   assert(r.row<height-1 && r.left<r.right && r.right<width);
   if(i)assert(r.row>spans[i-1].row || (r.row==spans[i-1].row && r.left>spans[i-1].right));
   for(unsigned x=r.left;x<r.right;x++)seen[r.row*(width-1)+x]++;
  }
  for(int i=0;i<cells;i++)assert(seen[i]==!hidden[i]);
  free(spans);
 }
}

/* Include irregular spacing, a tall ridge, exact boundary ties and
 * opposing planes that entirely exclude the survey band. */
static void columns(void){
 float x[]={0,1,3,7,12,16,18},planes[6][3]={{1,0,0},{-1,0,0},{0,1,0},{0,0,1}};
 float offset[]={-3,12,-20,-4,0,0};
 unsigned l,r;
 assert(river_grid_columns(planes,offset,x,7,10,10,2,4,&l,&r));
 assert(l==1 && r==5);
 assert(!river_grid_columns(planes,offset,x,7,10,5,2,4,&l,&r));
 offset[0]=-14;
 assert(!river_grid_columns(planes,offset,x,7,10,10,2,4,&l,&r));
 /* Every point inside all six planes must keep its entire cell.
  * Vary the plane directions and the origin over long trips. */
 srand(7);
 for(int i=0;i<5000;i++){
  float origin=(i%3-1)*350000.f,grid[7];
  for(int j=0;j<7;j++)grid[j]=x[j]+origin;
  unsigned cell=rand()%6;
  float point[]={grid[cell]+(grid[cell+1]-grid[cell])*(rand()%101)/100.f,
                 (float)(rand()%21),origin+rand()%9};
  for(int j=0;j<6;j++){
   offset[j]=0;
   for(int k=0;k<3;k++){
    planes[j][k]=(rand()%201-100)*.01f;
    offset[j]-=planes[j][k]*point[k];
   }
  }
  assert(river_grid_columns(planes,offset,grid,7,10,10,origin,origin+8,&l,&r));
  assert(l<=cell && r>cell && r<7);
 }
}

static void sample_coverage(void){
 float eye[]={0,0,0},m[16]={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};
 struct river_raster r={m,eye,{400,300},{500,-500}};
 float point[]={10,-10,-10000},extent[]={0,0,0};
 assert(!river_between_samples(&r,point,extent,0)); /* tiny lamp on a sample */
 r.origin[0]+=.25;
 assert(river_between_samples(&r,point,extent,0));
 r.origin[0]-=.25;r.origin[1]+=.25;
 assert(river_between_samples(&r,point,extent,0));
 assert(!river_between_samples(&r,point,extent,6)); /* shifted up by survey */
 point[2]=-3200;
 assert(!river_between_samples(&r,point,extent,0));

 /* Invert the camera at known sample centers. Even with bank and pitch,
  * a box containing that point at any corner must survive. */
 eye[0]=25733;eye[1]=810;eye[2]=-40285;
 for(int i=0;i<10000;i++){
  float a=i*.023f,b=i*.011f,c=cosf(a),s=sinf(a),u=cosf(b),v=sinf(b);
  m[0]=c;m[4]=-s*u;m[8]=s*v;
  m[1]=s;m[5]=c*u;m[9]=-c*v;
  m[2]=0;m[6]=v;m[10]=u;
  r.origin[0]=864.5+(i%4)*.125;r.origin[1]=496.5-(i%4)*.125;
  double depth=4000+i*5;
  double x=((i*31)%1729+.5-r.origin[0])*depth/r.scale[0];
  double y=((i*97)%993+.5-r.origin[1])*depth/r.scale[1];
  for(int axis=0;axis<3;axis++){
   extent[axis]=(i*(axis+1))%29;
   point[axis]=eye[axis]+x*m[4*axis]+y*m[4*axis+1]-depth*m[4*axis+2]
              +((i>>axis)&1?1:-1)*extent[axis];
  }
  assert(!river_between_samples(&r,point,extent,0));
 }
}
static void panel_rows(void){
 unsigned char panel[3*4*4];
 memset(panel,255,sizeof(panel));
 assert(river_opaque_rows(panel,3,4)==4);
 panel[(3+2)*4+3]=254;
 assert(river_opaque_rows(panel,3,4)==2);
 panel[9*4+3]=0;
 assert(!river_opaque_rows(panel,3,4));
}
int main(void){
 sample_coverage();panel_rows();columns();cut_grid();
 const float center[]={100,0,200},extent[]={3,4,5};
 const float edge[]={113,200,10},outside[]={114,200,10};
 assert(!river_masked_block(center,extent,NULL,NULL));
 assert(!river_masked_block(center,extent,edge,NULL));
 assert(river_masked_block(center,extent,outside,NULL));
 assert(river_masked_block(center,extent,NULL,center));
 const float above[]={100,156,200},past[]={100,0,355};
 assert(!river_masked_block(center,extent,NULL,above));
 assert(!river_masked_block(center,extent,NULL,past));
 enum { opaque=195,total=opaque+6 };
 float mesh[total][7]={0};
 for(unsigned i=0;i<total;i++){
  mesh[i][0]=i%5;
  mesh[i][6]=i<opaque?.013f:i<opaque+3?.298f:.351f;
 }
 mesh[5][6]=.216f; /* Same position, different material. */
 mesh[6][3]=.6f;   /* Same position, different tint. */
 unsigned saved,indices[opaque];
 int16_t sites[opaque][2]={0};
 sites[7][0]=1;
 river_index_vertices(mesh[0],opaque,sites,indices);
 assert(indices[2]!=indices[7] && indices[3]==indices[8]);
 unsigned *packed=river_pack_city(mesh[0],opaque,total,&saved);
 assert(packed && saved*sizeof(mesh[0])>opaque*sizeof(unsigned));
 float *out=(float *)(packed+opaque);
 for(unsigned i=0;i<opaque;i++){
  assert(packed[i]<opaque-saved);
  assert(!memcmp(mesh[i],out+7*packed[i],sizeof(mesh[i])));
 }
 assert(!memcmp(mesh[opaque],out+7*(opaque-saved),6*sizeof(mesh[0])));
 free(packed);
 /* No savings or no opaque section must reset a recycled slot. */
 assert(!river_pack_city(mesh[0],3,3,&saved) && !saved);
 saved=5;
 assert(!river_pack_city(mesh[opaque],0,6,&saved) && !saved);
 return 0;
}
""")
