/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Driver cabin. Slot zero also supplies the fallback panorama.
 * Row zero of the render target is the top of the image. */
static void car_capture_mirror(struct gpu_scene *s,int x,int y,int w,int h,int slot,Uint32 now){
 glActiveTexture(GL_TEXTURE0);
 if(!s->car_mirror[slot])glGenTextures(1,&s->car_mirror[slot]);
 glBindTexture(GL_TEXTURE_2D,s->car_mirror[slot]);
 if(w!=s->mirror_w[slot] || h!=s->mirror_h[slot]){
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
  glCopyTexImage2D(GL_TEXTURE_2D,0,GL_RGB,x,y,w,h,0);
  s->mirror_w[slot]=w;s->mirror_h[slot]=h;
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
 float x=side?.895f*side:.11f,y=side?-.126f:.853f;
 float a=side?.083f:.19f,b=side?(tall==2?.17f:tall?.113f:.067f):.082f;
 /* Looking aft puts the driver's left on the right of the raw image.
  * Reflect the sampled image once, with overlap into the centre view. */
 int door=side<0?1:2;
 int slot=side && s->mirror_split && s->mirror_w[door]?door:0;
 float du=slot?.47f:side?.174f:.201f,u=slot?.5f:.5f-.212f*side;
 /* Adjust the crop to the display aspect so a following car stays in proportion. */
 float dv=(float)s->mirror_w[slot]/s->mirror_h[slot]*du*b/(a*aspect);
 if(dv>.5f){du*=.5f/dv;dv=.5f;}
 glColor3f(.034f,.039f,.044f);
 if(side){
  glBegin(GL_QUADS);
  glVertex2f(.777f*side,-.36f);glVertex2f(.774f*side,-.28f);
  glVertex2f(.874f*side,y-.01f);glVertex2f(.923f*side,y-.055f);
  glEnd();
 }
 else glRectf(x-.019f,.89f,x+.019f,1);
 if(side){
  glColor3f(paint[0]*light,paint[1]*light,paint[2]*light);
  cabin_panel(x-a-.018f,y-b-.018f,2*a+.036f,2*b+.052f,.055f);
  glColor3f(.034f,.039f,.044f);
 }
 cabin_panel(x-a-.014f,y-b-.022f,2*a+.028f,2*b+.044f,.038f);
 glColor3f(.21f,.24f,.26f);
 cabin_panel(x-a-.004f,y-b-.006f,2*a+.008f,2*b+.012f,.024f);
 glBindTexture(GL_TEXTURE_2D,s->car_mirror[slot]);glEnable(GL_TEXTURE_2D);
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
 /* The alert belongs to the housing, independent of mirror refresh rate. */
 if(side && (s->mirror_alerts&(side<0?1:2))){
  glPushMatrix();glTranslatef(x+side*(a-.029f),y+b-.043f,0);glScalef(1.f/aspect,1,1);
  glBegin(GL_TRIANGLES);
  glColor3f(.10f,.05f,.015f);
  glVertex2f(-.038f,-.03f);glVertex2f(.038f,-.03f);glVertex2f(0,.039f);
  glColor3f(1,.69f,.04f);
  glVertex2f(-.031f,-.026f);glVertex2f(.031f,-.026f);glVertex2f(0,.03f);
  glEnd();
  glColor3f(.12f,.055f,.005f);
  glRectf(-.004f,-.009f,.004f,.011f);glRectf(-.004f,-.021f,.004f,-.014f);
  glPopMatrix();
 }
}

/* Fixed-width, luminous cluster digits, in driver coordinates. */
static void car_speed(float speed,int electric,int gear){
 static const int segments[]={63,6,91,79,102,109,125,7,127,111};
 int mph=(int)roundf(fabsf(speed)*2.2369363f);
 /* Gear window to the left of the speedometer. */
 glPushMatrix();glTranslatef(-.161f,.003f,0);glScalef(.64f,.64f,1);
 glColor3f(.16f,.28f,.33f);cabin_panel(-.039f,-.057f,.078f,.114f,.014f);
 glColor3f(.74f,.97f,1.f);
 int number=gear<0?80:electric?94:segments[gear%10];
 const float bars[7][4]={{-.02f,.036f,.02f,.044f},{.012f,0,.02f,.04f},{.012f,-.04f,.02f,0},
  {-.02f,-.044f,.02f,-.036f},{-.02f,-.04f,-.012f,0},{-.02f,0,-.012f,.04f},{-.02f,-.004f,.02f,.004f}};
 for(int i=0;i<7;i++)if(number&(1<<i))glRectfv(bars[i],bars[i]+2);
 glPopMatrix();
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

static void glove(float light,int sport){
 /* Leather gauntlet, raised knuckles, folded fingers and opposing thumb.
  * Local X is outward from the rim on both hands. */
 glColor3f(.037f,.046f,.059f);
 glBegin(GL_QUADS);
 glVertex3f(.33f,-.06f,.013f);glVertex3f(.46f,-.06f,.013f);
 glColor3f(.10f,.115f,.14f);glVertex3f(.62f,-.44f,.04f);glVertex3f(.38f,-.44f,.04f);
 glEnd();
 glColor3f(.022f,.027f,.034f);cabin_panel(.326f,-.102f,.145f,.21f,.061f);
 for(int j=0;j<4;j++){
  float y=-.05f+j*.043f;
  glColor3f(.055f,.065f,.076f);cabin_panel(.34f,y,.11f,.041f,.020f);
  glColor3f(.19f*light,.205f*light,.23f*light);cabin_panel(.373f,y+.018f,.07f,.016f,.008f);
 }
 glColor3f(.13f*light,.14f*light,.155f*light);cabin_panel(.317f,-.067f,.068f,.154f,.032f);
 glColor3f(.235f*light,.24f*light,.26f*light);cabin_panel(.32f,.006f,.029f,.074f,.014f);
 glColor3f(sport?.69f*light:.29f*light,.14f*light,.12f*light);
 cabin_panel(.333f,-.101f,.13f,.015f,.006f);
}

/* Shade the leather cross section around the rim. Project its tilt toward
 * the dash, keeping the spokes and hub in front of the gauge binnacle. */
static void car_wheel(float steer,float light,int sport,int tall,const float *paint){
 glPushMatrix();glTranslatef(0,-.925f,0);glScalef(1.11f,tall?.86f:1.035f,1);
 glRotatef(-10.f,1,0,0);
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
    glVertex3f(r*x,r*y/(1.f+.055f*y),.025f*sinf(t*3.14159f));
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
 for(int hand=-1;hand<=1;hand+=2){
  glPushMatrix();glScalef(hand,1,1);glRotatef(18,0,0,1);glove(light,sport);glPopMatrix();
 }
 glPopMatrix();
}

static float car_hood_edge(int tall,int sport){return tall?-.64f:sport?-.525f:-.58f;}

static const float car_roof_edge=.951f,car_door_edge=.753f;

static float car_hood_line(float edge,float x){return edge-.096f*x*x;}

static float car_visible_height(const float *ride,float x){
 int kind=(int)ride[3],tall=kind==5||kind==11||kind==12||kind==62;
 return .5f*(1.f-car_hood_line(car_hood_edge(tall,kind==10),x));
}

static void car_hood(const float *color,int tall,int sport,float light){
 float edge=car_hood_edge(tall,sport);
 /* Curved hood with raised fenders, and a stitched two-piece dash. */
 glBegin(GL_QUAD_STRIP);
 for(int i=-50;i<=50;i++){
  float x=i*.02f,ridge=expf(-85.f*(fabsf(x-.06f)-.62f)*(fabsf(x-.06f)-.62f));
  float y=car_hood_line(edge,x)+ridge*.046f;
  glColor3f(light*(.16f+color[0]*.8f+ridge*.13f),light*(.2f+color[1]*.8f+ridge*.15f),light*(.24f+color[2]*.8f+ridge*.16f));
  glVertex2f(x,y);glColor3f(.28f*color[0],.28f*color[1],.28f*color[2]);glVertex2f(x,y-.11f);
 }
 glEnd();
}

static void cabin_dial(float x,float radius,float ratio,int warm){
 glPushMatrix();glTranslatef(x,-.018f,0);glScalef(radius,radius,1);
 glColor3f(.35f,.34f,.31f);cabin_panel(-1,-1,2,2,1);
 glColor3f(.03f,.041f,.05f);cabin_panel(-.94f,-.94f,1.88f,1.88f,.94f);
 glColor3f(.88f,warm?.69f:.95f,warm?.38f:1.f);
 glBegin(GL_LINES);
 for(int i=0;i<=20;i++){
  float a=3.82f-i*.225f,r=i%4?.75f:.60f;
  glVertex2f(r*cosf(a),r*sinf(a));glVertex2f(.87f*cosf(a),.87f*sinf(a));
 }
 glEnd();
 glRotatef(219.f-258.f*fminf(1.f,ratio),0,0,1);
 glColor3f(1.f,.24f,.06f);glRectf(-.19f,-.048f,.79f,.048f);
 glColor3f(.55f,.55f,.52f);cabin_panel(-.12f,-.12f,.24f,.24f,.12f);
 glPopMatrix();
}

/* Municipal cab-over. The hydraulic display follows actual work engagement. */
static void work_console(int sweep,int live,const float *paint,float light,float age,float aspect){
 glPushMatrix();glTranslatef(.458f,-.724f,0);glScalef(.84f/aspect,1,1);
 glColor3f(.055f,.062f,.068f);cabin_panel(-.36f,-.29f,.73f,.46f,.046f);
 glColor3f(.24f*light,.26f*light,.27f*light);cabin_panel(-.35f,-.28f,.71f,.44f,.036f);
 glColor3fv(paint);cabin_panel(-.33f,.1f,.67f,.043f,.012f);
 glColor3f(.02f,.029f,.031f);cabin_panel(-.33f,-.19f,.42f,.28f,.024f);
 glColor3f(.04f,.092f,.107f);cabin_panel(-.312f,-.17f,.38f,.244f,.02f);
 glColor3f(live?.32f:1.f,live?1.f:.65f,.23f);
 if(sweep){
  for(int i=-1;i<2;i+=2){
   glPushMatrix();glTranslatef(-.12f+i*.092f,-.045f,0);
   if(live)glRotatef(age*215*i,0,0,1);
   for(int j=0;j<10;j++){glRectf(-.007f,.033f,.007f,.072f);glRotatef(36,0,0,1);}
   cabin_panel(-.024f,-.024f,.048f,.048f,.024f);glPopMatrix();
  }
 }else{
  float lift=live?.046f*(1.f-cosf(age*4.19f)):0;
  glRectf(-.252f,-.124f,-.239f,.031f);glRectf(-.009f,-.124f,.004f,.031f);
  glRectf(-.275f,lift-.132f,.027f,lift-.115f);
  cabin_panel(-.21f,lift-.104f,.17f,.061f,.009f);
 }
 for(int i=0;i<3;i++){
  float x=.11f+i*.08f;
  glColor3f(.04f,.05f,.06f);cabin_panel(x,-.021f,.062f,.104f,.009f);
  glColor3f(.14f,.16f,.17f);glRectf(x+.009f,.021f,x+.053f,.068f);
  glColor3f(live?.2f:.43f,live?.93f:.29f,.1f);glRectf(x+.013f,.002f,x+.049f,.014f);
 }
 for(int i=0;i<2;i++){
  float x=.17f+i*.116f;
  glColor3f(.035f,.037f,.038f);cabin_panel(x-.054f,-.17f,.108f,.108f,.054f);
  glColor3f(.9f,i?.18f:.65f,.06f);cabin_panel(x-.041f,-.15f,.082f,.082f,i?.041f:.012f);
 }
 glPopMatrix();
}

static void car_dash(const float *ride,const float *color,float aspect,int tall,int sport,float light,float age){
 unsigned work=(unsigned)ride[4]>>21;
 float edge=car_hood_edge(tall,sport);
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
 if(work)work_console(work&2,work&4,color,light,age,aspect);
 else{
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
 }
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
 /* The rev strip follows the wheel opening. */
 float ratio=fminf(1,ride[6]/(ev?14500.f:7000.f));
 if(ride[3]==61){
  cabin_dial(0,.138f,fabsf(ride[2])/44.704f,1);
 }else if(tall || ride[3]==17){
  cabin_dial(-.249f,.102f,ride[6]/(work?3000.f:tall?4200.f:6500.f),0);
  cabin_dial(.224f,.102f,fabsf(ride[2])/(work?(work&2?16.f:24.f):53.6448f),0);
 }else if(ev){
  /* Blue motor speed and green braking demand share a central zero. */
  glColor3f(.09f,.20f,.24f);glRectf(-.19f,.052f,.19f,.074f);
  glColor3f(.19f,.95f,.82f);glRectf(-.05f,.052f,-.05f-.14f*ride[9],.074f);
  glColor3f(.23f,.69f,1.f);glRectf(-.05f,.052f,-.05f+.24f*ratio,.074f);
 }else for(int i=0;i<36;i++){
  float x=(i-18)*.012f,y=.060f-1.17f*x*x-(tall?.008f:0);
  if(i>=32)glColor3f(.87f,.108f,.047f);
  else if(i<ratio*36)glColor3f(ev?.14f:.78f,.92f,1);
  else glColor3f(.135f,.182f,.22f);
  glRectf(x,y,x+.009f,y+(i%4?.011f:.019f));
 }
 if(ride[3]!=61)car_speed(ride[2],ev,(int)ride[7]);
 if(sport && ratio>.82f){
  glColor3f(1.f,.30f,.06f);
  for(int i=0;i<5 && ratio>.82f+i*.035f;i++)glRectf(i*.023f-.055f,.087f,i*.023f-.038f,.101f);
 }
 if(fabsf(ride[8])>.18f && fmodf(age,.78f)<.39f){
  glColor3f(.13f,1.f,.38f);float side=copysignf(1.f,ride[8]);
  glBegin(GL_TRIANGLES);glVertex2f(.26f*side,0);glVertex2f(.212f*side,.026f);glVertex2f(.212f*side,-.026f);glEnd();
 }
 glPopMatrix();
 car_wheel(ride[1],light,sport,tall,color);
 glPopMatrix();
}

/* The short posts end at the upholstered shoulder, above the parcel shelf. */
static void rear_bench(float sill,float aspect,float light){
 float shoulder=sill-.095f;
 glBegin(GL_QUADS);
 glColor3f(.16f*light,.18f*light,.20f*light);glVertex2f(-1,shoulder);glVertex2f(1,shoulder);
 glColor3f(.044f,.049f,.056f);glVertex2f(1,-1);glVertex2f(-1,-1);
 glEnd();
 for(int side=-1;side<=1;side+=2){
  glPushMatrix();glTranslatef(side*.536f,shoulder,0);
  float width=fminf(.185f,.235f/aspect);
  glColor3f(.30f*light,.33f*light,.36f*light);
  for(int i=-1;i<=1;i+=2)glRectf(i*.41f*width-.006f,0,i*.41f*width+.006f,.065f);
  glColor3f(.047f,.052f,.059f);cabin_panel(-width,.034f,2*width,.184f,.055f);
  glColor3f(.21f*light,.23f*light,.25f*light);cabin_panel(.01f-width,.047f,2*width-.02f,.16f,.049f);
  glColor3f(.115f*light,.126f*light,.14f*light);cabin_panel(.016f-width,.043f,2*width-.032f,.153f,.045f);
  glColor3f(.064f*light,.071f*light,.077f*light);cabin_panel(-.44f,-.76f,.88f,.78f,.11f);
  glColor3f(.21f*light,.23f*light,.25f*light);cabin_panel(-.427f,-.76f,.854f,.77f,.10f);
  glColor3f(.12f*light,.135f*light,.15f*light);cabin_panel(-.423f,-.78f,.846f,.777f,.1f);
  glBegin(GL_QUAD_STRIP);
  for(int j=-12;j<=12;j++){
   float x=j/12.f,v=light*(.075f+.08f*x*x);
   glColor3f(v,v*1.10f,v*1.22f);glVertex2f(x*.27f,-.07f-.05f*x*x);
   glColor3f(v*.55f,v*.61f,v*.69f);glVertex2f(x*.32f,-.75f);
  }
  glEnd();
  glPopMatrix();
 }
}

/* A seated walker in the eye-space cabin. The passenger turns toward
 * the driver intermittently. Keep the head clear of the roof on both rigs. */
static void front_passenger(struct gpu_scene *s,unsigned seed,float wide,float age,float light){
 float anchors[2][3]={{0}},time=age+seed%17;
 float look=fmaxf(0.f,sinf(.80f*time)-.45f);
 float motion[7]={1,0,0,-.82f*look,0,0,.024f*sinf(time*2.2f)};
 glPushAttrib(GL_DEPTH_BUFFER_BIT|GL_ENABLE_BIT|GL_LIGHTING_BIT|GL_CURRENT_BIT);
 float ambient[]={light*.82f,light*.81f,light*.8f,1.f},sun[]={.4f,.75f,.5f,0.f};
 glLightfv(GL_LIGHT0,GL_AMBIENT,ambient);
 glLightfv(GL_LIGHT0,GL_POSITION,sun);
 glEnable(GL_DEPTH_TEST);glDepthMask(GL_TRUE);glDepthFunc(GL_LEQUAL);glDepthRange(0.,.001);
 glDisable(GL_CULL_FACE);
 glPushMatrix();
 /* The windshield lies on the negative Z axis. */
 /* A tilted seatback and adjustable padded restraint behind the walker. */
 glTranslatef(fminf(.81f,wide*.79f),0,.065f);
 glPushMatrix();glRotatef(-90,0,1,0);glRotatef(-10,0,0,1);
 glColor3f(.04f,.046f,.06f);
 cabin_panel(.08f,-.8f,.19f,.71f,.07f);
 glColor3f(.11f*light,.12f*light,.14f*light);
 cabin_panel(.095f,-.8f,.157f,.69f,.064f);
 glColor3f(.32f*light,.35f*light,.38f*light);glRectf(.166f,-.10f,.186f,.02f);
 glColor3f(.035f,.04f,.05f);cabin_panel(.112f,-.05f,.145f,.253f,.046f);
 glColor3f(.095f*light,.11f*light,.12f*light);cabin_panel(.122f,-.04f,.126f,.233f,.041f);
 glPopMatrix();
 glTranslatef(0,-1.49f,0);
 glScalef(.91f,.94f,-.94f);
 glRotatef(-6.f*look,0,1,0);
 market_person_draw(&s->people[seed&1],0,40.f,market_dyes[market_choice(seed,2,20)],
                    ((int)((seed>>2)&15u)-7)*.009f,seed,anchors,motion,NULL,0);
 walker_hair(s,seed,40.f,motion,anchors);
 glPopMatrix();
 glPopAttrib();
}

static void car_interior(struct gpu_scene *s,const float *ride,int w,int h,int weather,float age,float daylight){
 int kind=(int)ride[3],paint=(int)ride[4]%32;
 int sport=kind==10,tall=kind==5||kind==11||kind==12||kind==62,rear=ride[0]==21.f;
 unsigned work=(unsigned)ride[4]>>21;
 const float green[]={.08f,.39f,.29f},amber[]={.92f,.42f,.055f};
 const float *color=work?(work&2?amber:green):fleet_paint[kind==5&&!paint?2:paint%10];
 float aspect=(float)w/h;
 glMatrixMode(GL_PROJECTION);glLoadIdentity();glOrtho(-1,1,1,-1,-1,1);
 glMatrixMode(GL_MODELVIEW);glLoadIdentity();glUseProgram(0);
 glActiveTexture(GL_TEXTURE0);glDisable(GL_TEXTURE_2D);glDisable(GL_DEPTH_TEST);glDisable(GL_BLEND);
 glLineWidth(1.f);
 float light=.38f+.62f*daylight;
 if(rear && tall)return; /* external reversing camera */
 /* Driver-centred perspective, in units of the eye-to-windscreen
  * distance. Each door meets the glass at the corresponding pillar. */
 float glance=ride[5],wide=.5543f*aspect;
 glMatrixMode(GL_PROJECTION);glLoadIdentity();
 glFrustum(-wide*.1,wide*.1,.05543,-.05543,.1,6.);
 glMatrixMode(GL_MODELVIEW);glLoadIdentity();
 glRotatef(glance*57.29578f,0,1,0);
 float edge=sport?-.45f:tall?-.68f:-.57f;
 for(int side=-1;side<=1;side+=2){
  glPushMatrix();
  glTranslatef(side*wide,0,0);glRotatef(-90.f*side,0,1,0);
  glScalef(side,.5543f,1);
  glColor3f(.048f,.055f,.068f);
  glRectf(-1,.88f,1.32f,4);
  glRectf(-1,-4,1.32f,edge);
  glBegin(GL_QUADS);
  glVertex2f(.46f,1);glVertex2f(.64f,1);glVertex2f(.53f,edge);glVertex2f(.35f,edge);
  glEnd();
  glColor3f(.17f*light,.19f*light,.21f*light);glRectf(-1,edge-.065f,1.32f,edge);
  glColor3f(.035f,.04f,.044f);cabin_panel(-.56f,edge-.25f,.32f,.13f,.05f);
  glColor3f(.47f*light,.50f*light,.53f*light);cabin_panel(-.53f,edge-.20f,.26f,.048f,.02f);
  glColor3f(.23f*light,.25f*light,.28f*light);cabin_panel(-.72f,edge-.55f,1.18f,.22f,.09f);
  glColor3f(.095f*light,.11f*light,.14f*light);cabin_panel(-.72f,edge-.56f,1.18f,.21f,.09f);
  glPopMatrix();
 }
 glPushMatrix();
 glTranslatef(0,0,-1);glScalef(wide,.5543f,1);
 glColor3f(.048f,.054f,.064f);glRectf(-1,car_roof_edge,1,4);glRectf(-1,-4,1,-.91f);
 if(!rear){
  float rake=work?.736f:sport?.535f:tall?.66f:.59f;
  float sill=-.68f;
  if(work){
   glColor3f(.085f,.10f,.11f);glRectf(-1.f,-1.f,1.f,-.69f);
   glColor3f(.042f,.05f,.06f);glRectf(-1.f,.871f,1.f,1.1f);
   for(int i=-1;i<=1;i+=2){
    glColor3f(.19f*light,.21f*light,.22f*light);cabin_panel(i*.53f-.21f,.85f,.42f,.18f,.026f);
    glColor3fv(color);glRectf(i*.53f-.189f,.87f,i*.53f+.189f,.881f);
   }
  }else car_hood(color,tall,sport,light);
  /* Limit the blades to the windscreen, behind its pillars and trim. */
  if(fabsf(glance)<1.65f && (weather==2 || weather==5 || weather==6)){
   glPushAttrib(GL_TRANSFORM_BIT|GL_ENABLE_BIT);
   for(int side=0;side<2;side++){
    double slope=(.77-rake)/(1.-sill);
    GLdouble plane[]={side?1.:-1.,-slope,0.,rake+slope};
    glClipPlane(GL_CLIP_PLANE0+side,plane);
    glEnable(GL_CLIP_PLANE0+side);
   }
   wet_windshield(w,h,weather,age);
   glPopAttrib();
  }
  for(int side=-1;side<=1;side+=2){
   glBegin(GL_QUAD_STRIP);
   for(int i=0;i<=4;i++){
    float t=.25f*i,shade=.065f+.15f*sinf(t*3.14159f);
    glColor3f(.86f*shade,.93f*shade,shade);
    glVertex2f(side*(rake+t*.083f),1);
    glVertex2f(side*(.756f+t*.061f),sill);
   }
   glEnd();
  }
 }
 glPopMatrix();
 if(rear || fabsf(glance)>.67f){
  float sill=sport?-.42f:-.59f,rake=sport?.55f:.73f;
  glPushMatrix();glTranslatef(0,0,1.32f);glRotatef(180,0,1,0);glScalef(wide,.5543f,1);
  glColor3f(.048f,.054f,.064f);glRectf(-1,.8f,1,4);glRectf(-1,-4,1,sill);
  for(int side=-1;side<=1;side+=2){
   glBegin(GL_QUADS);glVertex2f(side*rake,.8f);glVertex2f(side,.8f);
   glVertex2f(side,sill);glVertex2f(side*.97f,sill);glEnd();
  }
  glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
  glColor4f(.32f,.16f,.065f,.33f);
  glBegin(GL_LINES);
  for(float y=sill+.12f;y<.75f;y+=.14f){
   float extent=.96f-(.97f-rake)*(y-sill)/(.8f-sill);
   glVertex2f(-extent,y);glVertex2f(extent,y);
  }
  glEnd();glDisable(GL_BLEND);
  glColor3fv(color);glRectf(-1,-1,1,sill);
  glColor3f(.13f,.15f,.17f);glRectf(-1,-1,1,sill-.025f);
  glColor3f(.052f,.062f,.07f);glRectf(-1,-1,1,sill-.16f);
  rear_bench(sill,aspect,.36f+.64f*daylight);
  glPopMatrix();
 }
 unsigned passenger=((unsigned)ride[4]&0x1fffff)>>5;
 if(passenger && glance>.48f && !rear)front_passenger(s,passenger-1,wide,age,light);
 if(rear)return;
 glTranslatef(0,0,-1);glScalef(wide,.5543f,1);
 /* Door tops and mirror mounts lie beyond the windscreen pillars. */
 for(int side=-1;side<=1;side+=2){
  if(s->mirror_w[0])car_glass(s,side,aspect,work?2:tall,color,.36f+.58f*daylight);
  glBegin(GL_QUADS);
  glColor3f(.18f,.19f,.205f);glVertex2f(car_door_edge*side,-.272f);glVertex2f(side,-.374f);
  glColor3f(.048f,.054f,.064f);glVertex2f(side,-1);glVertex2f(.74f*side,-1);
  glEnd();
 }
 car_dash(ride,color,aspect,tall,sport,light,age);
 if(s->mirror_w[0])car_glass(s,0,aspect,tall,color,.36f+.58f*daylight);
}
