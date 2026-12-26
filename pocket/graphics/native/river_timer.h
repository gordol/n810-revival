/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Optional road-trip measurements. Poll earlier draws while the scene's
 * context is current. Never wait for the GPU or reuse an outstanding query. */
enum { RIVER_QUERIES=8, RIVER_ELAPSED=0x88BF };
struct river_timer {
 int requested,checked,active;
 const GLubyte *renderer;
 unsigned width,height,first,pending,skipped,ready;
 GLuint query[RIVER_QUERIES];
 Uint64 grid_rows,grid_triangles,direct_frames;
 Uint64 ns[RIVER_QUERIES];
 void (APIENTRY *result)(GLuint,GLenum,Uint64 *);
};

static void river_timer_begin(struct river_timer *t){
 if(!t->requested)return;
 if(!t->checked){
  t->checked=1;
  t->renderer=glGetString(GL_RENDERER);
  /* SDL can return non-null entry points even for unsupported extensions. */
  if(SDL_GL_ExtensionSupported("GL_ARB_timer_query"))
   t->result=SDL_GL_GetProcAddress("glGetQueryObjectui64v");
  if(!t->result && SDL_GL_ExtensionSupported("GL_EXT_timer_query"))
   t->result=SDL_GL_GetProcAddress("glGetQueryObjectui64vEXT");
  if(t->result){
   GLint bits=0;
   glGetQueryiv(RIVER_ELAPSED,GL_QUERY_COUNTER_BITS,&bits);
   if(bits<32)t->result=NULL;
   else glGenQueries(RIVER_QUERIES,t->query);
  }
 }
 if(!t->result)return;
 t->ready=0;
 while(t->pending){
  GLuint q=t->query[t->first],available=0;
  glGetQueryObjectuiv(q,GL_QUERY_RESULT_AVAILABLE,&available);
  if(!available)break;
  t->result(q,GL_QUERY_RESULT,&t->ns[t->ready++]);
  t->first=(t->first+1)%RIVER_QUERIES;
  t->pending--;
 }
 if(t->pending==RIVER_QUERIES){t->skipped++;return;}
 glBeginQuery(RIVER_ELAPSED,t->query[(t->first+t->pending)%RIVER_QUERIES]);
 t->active=1;
}

static void river_timer_end(struct river_timer *t){
 if(!t->active)return;
 glEndQuery(RIVER_ELAPSED);
 t->active=0;
 t->pending++;
}

static void river_timer_close(struct river_timer *t){
 if(t->result)glDeleteQueries(RIVER_QUERIES,t->query);
 memset(t,0,sizeof(*t));
}
