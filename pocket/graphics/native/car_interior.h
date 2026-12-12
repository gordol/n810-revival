/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Screen-space cabin. All three mirrors sample the same rearward frustum.
 * Row zero of the render target is the top of the image. */
static void car_capture_mirror(struct gpu_scene *s,int x,int y,int w,int h,Uint32 now){
 glActiveTexture(GL_TEXTURE0);
 if(!s->car_mirror)glGenTextures(1,&s->car_mirror);
 glBindTexture(GL_TEXTURE_2D,s->car_mirror);
 if(w!=s->mirror_w || h!=s->mirror_h){
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
  glCopyTexImage2D(GL_TEXTURE_2D,0,GL_RGB,x,y,w,h,0);
  s->mirror_w=w;s->mirror_h=h;
 }else glCopyTexSubImage2D(GL_TEXTURE_2D,0,0,0,x,y,w,h);
 s->mirror_time=now;s->mirror_frames=0;
}

static void cabin_panel(float x,float y,float w,float h,float r){
 glBegin(GL_TRIANGLE_FAN);
 for(int i=0;i<4;i++){
  float cx=x+((i==0||i==3)?w-r:r),cy=y+(i<2?h-r:r);
  for(int j=0;j<=4;j++){
   float a=(i*4+j)*.39269908f;
   glVertex2f(cx+r*cosf(a),cy+r*sinf(a));
  }
 }
 glEnd();
}

static void car_glass(struct gpu_scene *s,int side,float aspect,int tall,const float *paint,float light){
 float x=side?.877f*side:.11f,y=side?-.182f:.853f;
 float a=side?.103f:.19f,b=side?(tall?.136f:.087f):.082f;
 float du=side?.164f:.201f,u=.5f-.295f*side;
 /* Adjust the crop to the display aspect so a following car stays in proportion. */
 float dv=4.f*du*b/(a*aspect);
 if(dv>.5f){du*=.5f/dv;dv=.5f;}
 glColor3f(.034f,.039f,.044f);
 if(side)glRectf(x,-.25f,side,-.31f);
 else glRectf(x-.019f,.89f,x+.019f,1);
 if(side){
  glColor3f(paint[0]*light,paint[1]*light,paint[2]*light);
  cabin_panel(x-a-.018f,y-b-.018f,2*a+.036f,2*b+.052f,.055f);
  glColor3f(.034f,.039f,.044f);
 }
 cabin_panel(x-a-.014f,y-b-.022f,2*a+.028f,2*b+.044f,.038f);
 glColor3f(.21f,.24f,.26f);
 cabin_panel(x-a-.004f,y-b-.006f,2*a+.008f,2*b+.012f,.024f);
 glBindTexture(GL_TEXTURE_2D,s->car_mirror);glEnable(GL_TEXTURE_2D);
 glColor3f(.88f,.96f,1.f);
 glBegin(GL_TRIANGLE_FAN);
 for(int i=0;i<4;i++){
  for(int j=0;j<=4;j++){
   float t=(i*4+j)*.39269908f;
   float dx=((i==0||i==3)?1:-1)*(a-.018f)+.018f*cosf(t);
   float dy=(i<2?1:-1)*(b-.024f)+.024f*sinf(t);
   glTexCoord2f(u-du*dx/a,.5f-dv*dy/b);glVertex2f(x+dx,y+dy);
  }
 }
 glEnd();glDisable(GL_TEXTURE_2D);
}

/* Fixed-width, luminous cluster digits, in driver coordinates. */
static void car_speed(float speed,int electric){
 static const int segments[]={63,6,91,79,102,109,125,7,127,111};
 int mph=(int)roundf(fabsf(speed)*2.2369363f);
 glColor3f(electric?.35f:.91f,.98f,1);
 for(int i=0;i<3;i++){
  int digit=segments[mph%10];
  float x=.031f-i*.055f;
  if(digit&1)glRectf(x,.036f,x+.037f,.043f);
  if(digit&2)glRectf(x+.032f,.002f,x+.04f,.039f);
  if(digit&4)glRectf(x+.032f,-.038f,x+.04f,-.002f);
  if(digit&8)glRectf(x,-.043f,x+.037f,-.036f);
  if(digit&16)glRectf(x-.003f,-.038f,x+.005f,-.002f);
  if(digit&32)glRectf(x-.003f,.002f,x+.005f,.039f);
  if(digit&64)glRectf(x,-.003f,x+.036f,.003f);
  mph/=10;
  if(!mph)break;
 }
 /* MPH */
 glColor3f(.74f,.83f,.88f);
 glBegin(GL_LINE_STRIP);
 glVertex2f(.084f,-.04f);glVertex2f(.084f,-.019f);glVertex2f(.092f,-.032f);
 glVertex2f(.10f,-.019f);glVertex2f(.10f,-.04f);glEnd();
 glBegin(GL_LINE_STRIP);
 glVertex2f(.11f,-.04f);glVertex2f(.11f,-.019f);glVertex2f(.123f,-.019f);
 glVertex2f(.123f,-.031f);glVertex2f(.11f,-.031f);glEnd();
 glBegin(GL_LINES);
 glVertex2f(.133f,-.04f);glVertex2f(.133f,-.019f);glVertex2f(.148f,-.04f);glVertex2f(.148f,-.019f);
 glVertex2f(.133f,-.03f);glVertex2f(.148f,-.03f);glEnd();
}

/* Shade the leather cross section around the rim. Project its tilt toward
 * the dash, keeping the spokes and hub in front of the gauge binnacle. */
static void car_wheel(float steer,float light,int sport,int tall,const float *paint){
 glPushMatrix();glTranslatef(0,-.925f,0);glScalef(1.11f,tall?.86f:1.035f,1);
 glRotatef(-100*steer,0,0,1);
 for(int side=-1;side<=1;side+=2){
  glPushMatrix();glScalef(side,1,1);
  glBegin(GL_QUADS);
  glColor3f(.22f,.24f,.25f);glVertex2f(.07f,.055f);glVertex2f(.37f,.095f);
  glColor3f(.055f,.064f,.077f);glVertex2f(.37f,-.01f);glVertex2f(.11f,-.105f);
  glColor3f(.55f*light,.59f*light,.61f*light);glVertex2f(.107f,-.07f);glVertex2f(.36f,0);
  glColor3f(.21f,.23f,.245f);glVertex2f(.36f,-.02f);glVertex2f(.11f,-.10f);
  glEnd();
  glColor3f(.026f,.029f,.037f);cabin_panel(.151f,-.017f,.137f,.079f,.02f);
  for(int j=0;j<3;j++){
   glColor3f(.116f,.134f,.146f);cabin_panel(.16f+.041f*j,-.007f,.034f,.055f,.009f);
   glColor3f(.71f,.76f,.78f);glRectf(.169f+.041f*j,.021f,.185f+.041f*j,.025f);
   if(!j)glRectf(.175f,.015f,.179f,.031f);
  }
  glPopMatrix();
 }
 for(int i=0;i<7;i++){
  glBegin(GL_QUAD_STRIP);
  for(int j=0;j<=96;j++){
   float angle=j*.06544985f,x=cosf(angle),y=sinf(angle);
   for(int k=i;k<=i+1;k++){
    float t=k/7.f,r=.318f+t*.075f;
    float spec=fmaxf(0,1.f-fabsf(t-.71f)*4);
    float tone=.026f+light*(.083f*sinf(t*3.14159f)+spec*(.06f+.055f*y)+.038f*y);
    if(sport && fabsf(x)>.95f && t<.32f)tone*=.65f;
    if(sport && j>=23 && j<=25)glColor3f(.66f*light,.14f*light,.065f*light);
    else glColor3f(tone*.92f,tone,tone*1.07f);
    glVertex2f(r*x,r*y/(1.f+.055f*y));
   }
  }
  glEnd();
 }
 glColor3f(.41f*light,.32f*light,.28f*light);
 glBegin(GL_LINES);
 for(int i=0;i<120;i++){
  float a=i*.05235988f;
  for(int j=0;j<2;j++){
   float x=cosf(a+j*.026f),y=sinf(a+j*.026f);
   glVertex2f(.326f*x,.326f*y/(1.f+.055f*y));
  }
 }
 glEnd();
 glColor3f(.023f,.028f,.035f);cabin_panel(-.172f,-.152f,.344f,.265f,.097f);
 glColor3f(.20f*light,.22f*light,.23f*light);cabin_panel(-.167f,-.15f,.334f,.258f,.092f);
 glColor3f(.098f*light,.107f*light,.12f*light);cabin_panel(-.159f,-.15f,.318f,.251f,.089f);
 glColor3f(.032f,.042f,.05f);cabin_panel(-.061f,-.046f,.122f,.092f,.045f);
 glColor3f(.72f*light,.76f*light,.79f*light);
 glBegin(GL_TRIANGLES);
 for(int i=-1;i<=1;i+=2){glVertex2f(0,-.023f);glVertex2f(i*.048f,.018f);glVertex2f(i*.014f,.014f);}
 glEnd();glColor3fv(paint);glRectf(-.006f,-.012f,.006f,.012f);
 glPopMatrix();
}

static void car_dash(const float *ride,const float *color,float aspect,int tall,int sport,float light,int w,int h,int weather,float age){
 float edge=tall?-.64f:sport?-.525f:-.58f;
 /* Curved hood with raised fenders, and a stitched two-piece dash. */
 glBegin(GL_QUAD_STRIP);
 for(int i=-50;i<=50;i++){
  float x=i*.02f,ridge=expf(-85.f*(fabsf(x-.06f)-.62f)*(fabsf(x-.06f)-.62f));
  float y=edge-.096f*x*x+ridge*.046f;
  glColor3f(light*(.16f+color[0]*.8f+ridge*.13f),light*(.2f+color[1]*.8f+ridge*.15f),light*(.24f+color[2]*.8f+ridge*.16f));
  glVertex2f(x,y);glColor3f(.28f*color[0],.28f*color[1],.28f*color[2]);glVertex2f(x,y-.11f);
 }
 glEnd();
 wet_windshield(w,h,weather,age);
 for(int j=0;j<5;j++){
  glBegin(GL_QUAD_STRIP);
  for(int i=-50;i<=50;i++){
   float x=i*.02f,roll=.05f*cosf(4*x-1.f);
   float lines[]={edge-.072f-.067f*x*x,-.753f+roll,-.78f+roll,-.796f+roll,-.82f+roll,-1.1f};
   float tones[]={.24f,.125f,.045f,.39f,.035f,.085f};
   for(int k=j;k<=j+1;k++){
    float v=light*tones[k]*(1.f-.34f*x*x);
    if(k==3 && sport)glColor3f(color[0]*light,color[1]*light,color[2]*light);
    else glColor3f(v*.9f,v,v*1.1f);
    glVertex2f(x,lines[k]);
   }
  }
  glEnd();
 }
 /* Seam running across the padded upper fascia. */
 glColor3f(.29f*light,.30f*light,.31f*light);
 glBegin(GL_LINES);
 for(int i=-80;i<80;i++){
  float x=i/80.f;
  glVertex2f(x,-.743f+.05f*cosf(4*x-1.f));
  glVertex2f(x+.007f,-.743f+.05f*cosf(4*(x+.007f)-1.f));
 }
 glEnd();
 /* Centre vents, thumb controls and hazard switch. */
 glPushMatrix();glTranslatef(-.092f+.976f/aspect,-.815f,0);glScalef(1.f/aspect,1,1);
 float vents=tall?.18f:.15f;
 for(int side=-1;side<=1;side+=2){
  glPushMatrix();glScalef(side,1,1);
  glColor3f(.39f*light,.42f*light,.44f*light);cabin_panel(.063f,-.079f,vents+.138f,.161f,.034f);
  glColor3f(.019f,.021f,.024f);cabin_panel(.071f,-.071f,vents+.122f,.145f,.028f);
  glColor3f(.135f*light,.15f*light,.164f*light);
  for(int i=-2;i<=2;i++)glRectf(.081f,i*.022f,vents+.18f,i*.022f+.008f);
  glColor3f(.48f*light,.52f*light,.55f*light);cabin_panel(.168f,-.009f,.067f,.022f,.006f);
  glPopMatrix();
 }
 glColor3f(.034f,.039f,.042f);cabin_panel(-.06f,-.075f,.12f,.154f,.02f);
 glColor3f(1,.21f,.14f);glBegin(GL_LINE_LOOP);glVertex2f(-.033f,-.026f);glVertex2f(.033f,-.026f);glVertex2f(0,.033f);glEnd();
 glPopMatrix();
 glPushMatrix();glTranslatef(-.092f,0,0);glScalef(1.f/aspect,1,1);
 /* Sculpted instrument hood, recessed display and speed ribbon. */
 glBegin(GL_QUAD_STRIP);
 for(int i=-30;i<=30;i++){
  float x=i/30.f,y=(tall?-.638f:-.55f)-.165f*x*x*x*x;
  glColor3f(.28f*light,.306f*light,.328f*light);glVertex2f(x*.535f,y);
  glColor3f(.035f,.04f,.046f);glVertex2f(x*.55f,y-.086f);
 }
 glEnd();
 glColor3f(.029f,.033f,.04f);cabin_panel(-.511f,-1.13f,1.022f,tall?.435f:.516f,.12f);
 glColor3f(.011f,.019f,.026f);cabin_panel(-.401f,-1.04f,.802f,tall?.328f:.41f,.119f);
 glPushMatrix();glTranslatef(0,tall?-.786f:-.744f,0);
 int ev=ride[3]==18;
 /* The speed ribbon follows the wheel opening. */
 float ratio=fminf(1,fabsf(ride[2])/(tall?38.f:sport?75.f:54.f));
 for(int i=0;i<36;i++){
  float x=(i-18)*.012f,y=.060f-1.17f*x*x-(tall?.008f:0);
  if(i>=32)glColor3f(.87f,.108f,.047f);
  else if(i<ratio*36)glColor3f(ev?.14f:.78f,.92f,1);
  else glColor3f(.135f,.182f,.22f);
  glRectf(x,y,x+.009f,y+(i%4?.011f:.019f));
 }
 car_speed(ride[2],ev);
 glPopMatrix();
 car_wheel(ride[1],light,sport,tall,color);
 glPopMatrix();
}

static void car_interior(struct gpu_scene *s,const float *ride,int w,int h,int weather,float age,float daylight){
 int kind=(int)ride[3],paint=(int)ride[4]%32;
 int sport=kind==10,tall=kind==5||kind==11||kind==12||kind==62,rear=ride[0]==21.f;
 const float *color=fleet_paint[kind==5&&!paint?2:paint%10];
 float aspect=(float)w/h;
 glMatrixMode(GL_PROJECTION);glLoadIdentity();glOrtho(-1,1,1,-1,-1,1);
 glMatrixMode(GL_MODELVIEW);glLoadIdentity();glUseProgram(0);
 glActiveTexture(GL_TEXTURE0);glDisable(GL_TEXTURE_2D);glDisable(GL_DEPTH_TEST);glDisable(GL_BLEND);
 glLineWidth(1.f);
 if(rear && tall)return; /* external reversing camera */
 float rake=rear?(sport?.55f:.73f):sport?.745f:tall?.94f:.835f;
 float sill=rear?(sport?-.42f:-.59f):-.68f;
 glColor3f(.048f,.054f,.064f);glRectf(-1,rear?.8f:.951f,1,1);
 for(int side=-1;side<=1;side+=2){
  glBegin(GL_QUAD_STRIP);
  for(int i=0;i<=4;i++){
   float t=.25f*i,shade=.065f+.15f*sinf(t*3.14159f);
   glColor3f(.86f*shade,.93f*shade,shade);
   glVertex2f(side*(rake+t*.135f),1);glVertex2f(side*(1.02f+t*.08f),sill);
  }
  glEnd();
 }
 if(rear){
  glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
  glColor4f(.32f,.16f,.065f,.33f);
  glBegin(GL_LINES);
  for(float y=sill+.12f;y<.75f;y+=.14f){
   float extent=1.f-(1.f-rake)*(y-sill)/(1.f-sill);
   glVertex2f(-extent,y);glVertex2f(extent,y);
  }
  glEnd();glDisable(GL_BLEND);
  glColor3fv(color);glRectf(-1,-1,1,sill);
  glColor3f(.13f,.15f,.17f);glRectf(-1,-1,1,sill-.025f);
  glColor3f(.052f,.062f,.07f);glRectf(-1,-1,1,sill-.16f);
  for(int side=-1;side<=1;side+=2){
   float x=side*.63f;
   glColor3f(.28f,.30f,.32f);
   for(int i=-1;i<=1;i+=2)glRectf(x+i*.07f,-1,x+i*.07f+.014f,sill);
   glColor3f(.04f,.047f,.056f);cabin_panel(x-.21f,sill-.09f,.42f,.32f,.073f);
   glColor3f(.095f,.111f,.126f);cabin_panel(x-.19f,sill-.07f,.38f,.28f,.06f);
  }
  return;
 }
 car_dash(ride,color,aspect,tall,sport,.38f+.62f*daylight,w,h,weather,age);
 if(s->mirror_w)for(int i=-1;i<=1;i++)car_glass(s,i,aspect,tall,color,.36f+.58f*daylight);
}
