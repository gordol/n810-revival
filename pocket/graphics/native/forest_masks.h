/* Procedural silhouettes. Keep the four masks in separate channels so
 * mip filtering never bleeds from one plant into another. */
enum { FOREST_SIZE = 512 };

static float forest_sample(uint32_t *state){
 *state=*state*1664525u+1013904223u;
 return (*state>>8)*(1.f/16777216.f);
}

/* Rasterize one tapered shoot in texture space. */
static void forest_shoot(unsigned char *map,int channel,float x,float y,float u,float v,float span,int tone){
 int steps=(int)(fmaxf(fabsf(u),fabsf(v))*1.4f)+1;
 for(int i=0;i<=steps;i++){
  float t=(float)i/steps,r=span*sqrtf(1.f-t)+.38f;
  float a=x+t*u,b=y+t*v;
  for(int j=(int)(b-r);j<=b+r;j++){
   if((unsigned)j>=FOREST_SIZE)continue;
   for(int k=(int)(a-r);k<=a+r;k++){
    if((unsigned)k>=FOREST_SIZE || (k-a)*(k-a)+(j-b)*(j-b)>r*r)continue;
    unsigned char *pixel=map+4*(j*FOREST_SIZE+k)+channel;
    if(*pixel<tone)*pixel=(unsigned char)tone;
   }
  }
 }
}

static GLuint forest_masks(void){
 uint32_t rng=3757;
 unsigned char *p=calloc(FOREST_SIZE*FOREST_SIZE,4);
 if(!p)return 0;
 /* Sword fern with alternating, serrated leaflets and a central rachis. */
 forest_shoot(p,0,256,0,0,510,5,255);
 for(int s=-1;s<=1;s+=2){
  for(int i=0;i<35;i++){
   float y=34+i*13.1f+3*s,t=y/512.f;
   float span=s*224*powf(sinf(3.14f*t),.63f)*(1.15f-.52f*t)*(.90f+.1f*forest_sample(&rng));
   for(int j=0;j<18;j++){
    float f=j/18.f;
    forest_shoot(p,0,256+span*f,y+f*(22+41*t)+11*f*f,span/18.f,3+3*t,
                 (5+1.65f*forest_sample(&rng))*(1-.86f*f),155+90*f);
   }
  }
  /* Subdivide the bough into sprays, then needles. */
  for(int i=0;i<22;i++){
   float y=8+i*21+10*forest_sample(&rng);
   float span=s*(.63f+.36f*forest_sample(&rng))*245*(1.f-y*y/235000.f);
   float dy=(512-y)*(.13f+.21f*forest_sample(&rng));
   forest_shoot(p,1,256,y,span,dy,5,155);
   for(int j=0;j<47;j++){
    float t=j/47.f,l=(1-.72f*t)*(.35f+.65f*forest_sample(&rng));
    forest_shoot(p,1,256+span*t,y+dy*t,l*(span*.23f+s*14),l*(j%2?49:-28),3,135+110*forest_sample(&rng));
   }
  }
  /* Uneven, upturned tips at the edges of overlapping conifer tiers. */
  for(int i=0;i<33;i++){
   float y=95+i*12.3f+15*forest_sample(&rng),h=y/512;
   float reach=238*s*powf(1-h,.71f)*(.42f+.58f*forest_sample(&rng));
   float bend=forest_sample(&rng);
   forest_shoot(p,2,256,y,reach*.84f,-(.84f*(82-36*.84f)+bend*9)*(1-h),3.4f,188);
   for(int j=0;j<55;j++){
    float t=j/55.f,drop=t*(82-36*t+9*bend-17*t*t)*(1-h);
    forest_shoot(p,2,256+reach*t,y-drop,reach*.09f,
      (forest_sample(&rng)-.51f)*(61-38*h),3,112+135*forest_sample(&rng));
   }
  }
 }
 forest_shoot(p,1,256,0,0,508,7,198);
 forest_shoot(p,2,256,0,0,511,10,211);
 /* Hanging epiphytes. Strands share tufts, then split into smaller tufts. */
 for(int i=0;i<36;i++){
  float x=43+i*12,depth=46+452*forest_sample(&rng);
  for(int j=0;j<11;j++){
   float a=x,b=0,limit=depth*(.38f+.62f*forest_sample(&rng));
   while(b<limit){
    float dx=9*(forest_sample(&rng)-.5f),dy=7+forest_sample(&rng)*9;
    forest_shoot(p,3,a,b,dx,dy,2.8f-b/240,123+130*forest_sample(&rng));
    a+=dx;b+=dy;
   }
  }
 }
 GLuint id=0;
 glGenTextures(1,&id);
 glBindTexture(GL_TEXTURE_2D,id);
 glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);
 glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
 glPixelStorei(GL_UNPACK_ALIGNMENT,1);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
 glPixelStorei(GL_UNPACK_SKIP_ROWS,0);glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);
 glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,FOREST_SIZE,FOREST_SIZE,0,GL_RGBA,GL_UNSIGNED_BYTE,p);
 glPopClientAttrib();
 free(p);
 glGenerateMipmap(GL_TEXTURE_2D);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR_MIPMAP_LINEAR);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
 return id;
}
