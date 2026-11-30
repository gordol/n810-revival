/* Shared by all Quad tree instances. Vertex layout is UV, shaded albedo, XYZ. */
int pocket_scene_quad_tree(void *ptr,unsigned wood,unsigned total,const float *vertices,
                           const unsigned char *flowers,const unsigned char *leaves){
 struct gpu_scene *s=ptr;
 if(!s||!wood||wood>=total||total>200000||!vertices||!flowers||!leaves)return -1;
 if(s->quad_tree)return 0;
 GLint previous;glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&previous);
 glGenBuffers(1,&s->quad_tree);glBindBuffer(GL_ARRAY_BUFFER,s->quad_tree);
 glBufferData(GL_ARRAY_BUFFER,total*8*sizeof(float),vertices,GL_STATIC_DRAW);
 glBindBuffer(GL_ARRAY_BUFFER,previous);
 glPushAttrib(GL_TEXTURE_BIT);glActiveTexture(GL_TEXTURE0);
 glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
 glPixelStorei(GL_UNPACK_ROW_LENGTH,0);glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);glPixelStorei(GL_UNPACK_SKIP_ROWS,0);
 glGenTextures(2,s->quad_textures);
 for(int i=0;i<2;i++){
  glBindTexture(GL_TEXTURE_2D,s->quad_textures[i]);
  glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,256,256,0,GL_RGBA,GL_UNSIGNED_BYTE,i?leaves:flowers);
  glGenerateMipmap(GL_TEXTURE_2D);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR_MIPMAP_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
 }
 glPopClientAttrib();glPopAttrib();
 s->quad_wood=wood;s->quad_cards=total-wood;
 return 0;
}

static void draw_quad_tree(struct gpu_scene *s,int season){
 if(!s->quad_tree)return;
 GLint previous;glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&previous);
 glPushAttrib(GL_ENABLE_BIT|GL_COLOR_BUFFER_BIT|GL_TEXTURE_BIT|GL_CURRENT_BIT);
 glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);
 glActiveTexture(GL_TEXTURE0);glClientActiveTexture(GL_TEXTURE0);
 glBindBuffer(GL_ARRAY_BUFFER,s->quad_tree);
 glInterleavedArrays(GL_T2F_C3F_V3F,0,0);
 glDisable(GL_CULL_FACE);glDisable(GL_LIGHTING);glDisable(GL_TEXTURE_2D);
 glDrawArrays(GL_TRIANGLES,0,s->quad_wood);
 if(season!=2){
  glEnable(GL_TEXTURE_2D);glEnable(GL_ALPHA_TEST);glAlphaFunc(GL_GREATER,.30f);
  glBindTexture(GL_TEXTURE_2D,s->quad_textures[season==3?0:1]);
  glTexEnvi(GL_TEXTURE_ENV,GL_TEXTURE_ENV_MODE,GL_MODULATE);
  if(season==1){glDisableClientState(GL_COLOR_ARRAY);glColor3f(.98f,.59f,.26f);}
  glDrawArrays(GL_TRIANGLES,s->quad_wood,s->quad_cards);
 }
 glPopClientAttrib();glPopAttrib();glBindBuffer(GL_ARRAY_BUFFER,previous);
}
