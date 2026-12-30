/* World-space market actors. Positions are simulated in metres on the CPU. */
static void market_body(float x,float y,float z,float rx,float ry,float rz,float r,float g,float b){
 glPushMatrix();glTranslatef(x,y,z);glScalef(rx,ry,rz);
 river_hiker_band(-1.f,-.55f,.12f,.85f,r,g,b);
 river_hiker_band(-.55f,.35f,.85f,1.f,r,g,b);
 river_hiker_band(.35f,1.f,1.f,.12f,r,g,b);
 glPopMatrix();
}

static void panel_faces(float x,float y,float z,float w,float h,float d,float r,float g,float b){
 for(int side=-1;side<=1;side+=2){
  glColor3f(r*.84f,g*.84f,b*.84f);
  glVertex3f(x+side*w,y,z-d);glVertex3f(x+side*w,y+h,z-d);
  glVertex3f(x+side*w,y+h,z+d);glVertex3f(x+side*w,y,z+d);
  glColor3f(r*.94f,g*.94f,b*.94f);
  glVertex3f(x-w,y,z+side*d);glVertex3f(x+w,y,z+side*d);
  glVertex3f(x+w,y+h,z+side*d);glVertex3f(x-w,y+h,z+side*d);
 }
 glColor3f(r,g,b);glVertex3f(x-w,y+h,z-d);glVertex3f(x+w,y+h,z-d);
 glVertex3f(x+w,y+h,z+d);glVertex3f(x-w,y+h,z+d);
}

static void market_panel(float x,float y,float z,float w,float h,float d,float r,float g,float b){
 glBegin(GL_QUADS);panel_faces(x,y,z,w,h,d,r,g,b);glEnd();
}

/* Cross sections run from tail to nose. Each has a sill, a shoulder and
 * an inset roof or hood, so the glazing follows the rake of the pillars. */
static const GLfloat fleet_paint[][3]={
 {.68f,.022f,.032f},{.14f,.27f,.41f},{.83f,.84f,.82f},{.12f,.15f,.18f},{.37f,.035f,.072f},
 {.58f,.61f,.64f},{.28f,.30f,.32f},{.065f,.073f,.080f},{.17f,.26f,.22f},{.57f,.50f,.40f}
};
/* Procedural vehicles have no mesh normals. Use the fleet shader's
 * face-normal material for all solid parts, then draw the lenses separately. */
static void body_finish(struct gpu_scene *s,float day,int amber){
 if(s->fleet_program){
  glUseProgram(s->fleet_program);glUniform1i(s->fleet_finish,amber?-5:-2);
 }else{
  glPushAttrib(GL_LIGHTING_BIT|GL_ENABLE_BIT|GL_CURRENT_BIT);
  glEnable(GL_LIGHTING);glDisable(GL_LIGHT0);glEnable(GL_COLOR_MATERIAL);
  glColorMaterial(GL_FRONT_AND_BACK,GL_AMBIENT_AND_DIFFUSE);
  glLightModelfv(GL_LIGHT_MODEL_AMBIENT,(GLfloat[]){.23f+.77f*day,.31f+.69f*day,.43f+.57f*day,1.f});
 }
}
static void end_body_finish(struct gpu_scene *s){
 if(s->fleet_program)glUseProgram(0);else glPopAttrib();
}

static void street_vehicle(struct gpu_scene *s,float day,int van,unsigned paint,int lamps,float travel){
 static const float coupe[][5]={
  {-2.18f,.78f,.76f,.82f,.70f},{-1.74f,.94f,.85f,.92f,.78f},
  {-1.26f,.98f,.87f,.97f,.78f},{-.70f,.96f,.89f,1.33f,.62f},
  {.14f,.94f,.89f,1.35f,.64f},{.93f,.93f,.80f,.88f,.79f},
  {1.66f,.91f,.73f,.79f,.76f},{2.18f,.74f,.56f,.63f,.65f}};
 static const float delivery[][5]={
  {-2.20f,.87f,1.16f,1.99f,.81f},{-1.96f,.94f,1.19f,2.08f,.85f},
  {-1.30f,.94f,1.19f,2.08f,.85f},{-.58f,.94f,1.19f,2.08f,.85f},
  {.46f,.93f,1.17f,2.02f,.82f},{1.18f,.90f,1.10f,1.26f,.80f},
  {1.75f,.88f,.99f,1.05f,.80f},{2.14f,.84f,.86f,.92f,.77f}};

 body_finish(s,day,van && (lamps>>14)==3 && (lamps&12));
 const float (*profile)[5]=van?delivery:coupe;
 const float *body=fleet_paint[van && !paint?2:paint%10];
 for(int i=0;i<7;i++)for(int side=-1;side<=1;side+=2){
  glBegin(GL_QUAD_STRIP);
  for(int edge=0;edge<4;edge++)for(int end=0;end<2;end++){
   const float *p=profile[i+end];
   float w=edge==0?p[1]*.90f:edge==1?p[1]:edge==2?p[4]:0.f;
   float y=edge==0?.33f:edge==1?p[2]:p[3];
   float light=edge==0?.45f:edge==1?.84f:1.f;
   int glass=(edge>=2 && (i==4 || (!van && i==2))) || (edge==1 && i==3);
   float sheen=edge==2?.20f:edge==3?.08f:0.f;
   if(glass)glColor3f(.08f+sheen,.14f+sheen,.20f+sheen);
   else glColor3f(light*body[0]+sheen*.45f,light*body[1]+sheen*.60f,light*body[2]+sheen*.70f);
   glVertex3f(side*w,y,p[0]);
  }
  glEnd();
 }
 for(int side=-1;side<=1;side+=2){
  const float *end=profile[side<0?0:7];
  glColor3f(body[0]*.85f,body[1]*.85f,body[2]*.85f);
  glBegin(GL_QUADS);
  glVertex3f(-end[1],end[2],end[0]);glVertex3f(end[1],end[2],end[0]);
  glVertex3f(end[4],end[3],end[0]);glVertex3f(-end[4],end[3],end[0]);
  glEnd();
  if(van && side<0)for(int k=-1;k<=1;k+=2)
   market_panel(k*.42f,1.32f,end[0]-.02f,.33f,.48f,.015f,.11f,.17f,.20f);
  market_panel(0,.32f,end[0],end[1]*.98f,end[2]-.32f,.018f,body[0],body[1],body[2]);
  market_panel(0,.38f,end[0]+side*.03f,.48f,.11f,.015f,.10f,.11f,.12f);
  if(side<0){
   market_panel(0,.51f,end[0]-.027f,.17f,.09f,.012f,.83f,.85f,.80f);
   if(!van)market_panel(0,.805f,end[0]+.05f,.76f,.035f,.075f,.14f,.14f,.15f);
  }
  for(int k=-1;k<=1;k+=2){
   float z=k*1.37f;
   glBegin(GL_QUAD_STRIP);
   for(int j=0;j<=24;j++){
    float a=j*.2617994f,y=.36f+.34f*cosf(a),wz=z+.34f*sinf(a);
    glColor3f(.065f,.07f,.074f);glVertex3f(side*.79f,y,wz);glVertex3f(side*.99f,y,wz);
   }
   glEnd();
   for(int ring=0;ring<2;ring++){
    float radius=ring?.215f:.34f;
    glBegin(GL_TRIANGLE_FAN);glColor3f(.12f,.13f,.14f);
    glVertex3f(side*(.992f+.002f*ring),.36f,z);
    for(int j=0;j<=24;j++){
     float shade=ring?(j%3==0?.32f:.68f):.095f;
     glColor3f(shade,shade,shade);glVertex3f(side*(.992f+.002f*ring),.36f+radius*cosf(j*.2617994f+travel/.34f),z+radius*sinf(j*.2617994f+travel/.34f));
    }
    glEnd();
   }
  }
 }
 end_body_finish(s);
 for(int side=-1;side<=1;side+=2){
  const float *end=profile[side<0?0:7];
  float rear=lamps&1?1.f:lamps&2?.58f:.12f+.28f*day;
  float front=lamps&2?1.f:.12f+.50f*day;
  for(int k=-1;k<=1;k+=2){
   int signal=lamps&(k<0?4:8);
   float x=k*end[1],y=end[2]-.14f,z=end[0]+side*.04f;
   if(side<0)market_panel(x*.69f,y,z,.12f,.085f,.02f,rear,.045f*rear,.022f*rear);
   else market_panel(x*.69f,y,z,.12f,.085f,.02f,front,front*.96f,front*.85f);
   float amber=signal?1.f:.08f+.21f*day;
   market_panel(x*.91f,y,z,.05f,.085f,.02f,amber,.52f*amber,.01f*amber);
  }
 }
}
static void steer_about(float degrees,float head){
 glTranslatef(0,0,head);glRotatef(degrees,0,1,0);glTranslatef(0,0,-head);
}
/* Frame tubes are in the wheel plane. A pair of forks straddles the tyre. */
static void bike_tube(float x,float y,float z,float ey,float ez,float r){
 float dy=ey-y,dz=ez-z,len=hypotf(dy,dz);
 glBegin(GL_QUAD_STRIP);
 for(int j=0;j<=8;j++){
  float a=j*.7853982f,xx=x+r*cosf(a),yy=r*sinf(a)*dz/len,zz=-r*sinf(a)*dy/len;
  glVertex3f(xx,y+yy,z+zz);glVertex3f(xx,ey+yy,ez+zz);
 }
 glEnd();
}
static void trail_bike(float steer,float phase,float travel){
 for(int wheel=-1;wheel<=1;wheel+=2){
  glPushMatrix();if(wheel>0)steer_about(steer,.33f);
  static const float section[][2]={{-.018f,.30f},{-.024f,.335f},{-.014f,.35f},{.014f,.35f},{.024f,.335f},{.018f,.30f}};
  for(int k=0;k<5;k++){
   float shade=k==2?.105f:.075f;
   glColor3f(shade,shade,shade+.01f);glBegin(GL_QUAD_STRIP);
   for(int j=0;j<=24;j++){
    float a=j*.2617994f;
    for(int edge=k;edge<=k+1;edge++)glVertex3f(section[edge][0],.36f+section[edge][1]*cosf(a),wheel*.57f+section[edge][1]*sinf(a));
   }
   glEnd();
  }
  glColor3f(.53f,.56f,.57f);glBegin(GL_LINES);
  for(int j=0;j<16;j++){
   float a=j*.3926991f+travel/.35f;glVertex3f((j%2?.038f:-.038f),.36f,wheel*.57f);
   glVertex3f(0,.36f+.30f*cosf(a),wheel*.57f+.30f*sinf(a));
  }
  glEnd();glPopMatrix();
 }
 glColor3f(.14f,.43f,.58f);
 bike_tube(0,.84f,-.19f,.80f,.38f,.028f);
 bike_tube(0,.80f,.38f,.38f,0,.037f);
 bike_tube(0,.38f,0,.91f,-.22f,.027f);
 for(int side=-1;side<=1;side+=2){
  float y=.38f+side*.16f*cosf(phase),z=side*.16f*sinf(phase);
  glColor3f(.29f,.30f,.31f);
  bike_tube(side*.10f,.38f,0,y,z,.014f);
  market_panel(side*.15f,y,z,.052f,.014f,.046f,.13f,.14f,.14f);
  glColor3f(.14f,.43f,.58f);
  bike_tube(side*.035f,.36f,-.57f,.84f,-.19f,.016f);
  bike_tube(side*.035f,.36f,-.57f,.38f,0,.019f);
 }
 glPushMatrix();steer_about(steer,.33f);
 glColor3f(.47f,.51f,.52f);
 for(int side=-1;side<=1;side+=2)bike_tube(side*.042f,.36f,.57f,.83f,.37f,.019f);
 bike_tube(0,.81f,.37f,1.02f,.33f,.023f);
 market_panel(0,1.01f,.33f,.30f,.024f,.016f,.48f,.52f,.53f);
 for(int side=-1;side<=1;side+=2)market_panel(side*.255f,1.005f,.33f,.07f,.034f,.023f,.10f,.11f,.12f);
 glPopMatrix();
 market_body(0,.91f,-.23f,.085f,.035f,.13f,.09f,.09f,.10f);
}

/* Low-detail wheels roll around the same lateral axle as the mesh wheels. */
static void rolling_wheel(float x,float radius,float z,float half_width,float travel){
 glPushMatrix();glTranslatef(x,radius,z);glRotatef(travel/radius*57.29578f,1,0,0);
 glColor3f(.08f,.085f,.09f);glBegin(GL_QUAD_STRIP);
 for(int j=0;j<=16;j++){
  float a=j*.3926991f,y=radius*cosf(a),w=radius*sinf(a);
  glVertex3f(-half_width,y,w);glVertex3f(half_width,y,w);
 }
 glEnd();
 for(int side=-1;side<=1;side+=2){
  glBegin(GL_TRIANGLE_FAN);glColor3f(.38f,.40f,.42f);glVertex3f(side*half_width,0,0);
  for(int j=0;j<=16;j++){
   float a=side*j*.3926991f;
   glColor3f(.09f,.095f,.10f);glVertex3f(side*half_width,radius*cosf(a),radius*sinf(a));
  }
  glEnd();glColor3f(.62f,.64f,.66f);glBegin(GL_TRIANGLES);
  for(int j=0;j<5;j++){
   float a=side*j*1.2566371f,r=radius*.59f,face=side*(half_width+.002f);
   glVertex3f(face,0,0);glVertex3f(face,r*cosf(a),r*sinf(a));
   glVertex3f(face,r*cosf(a+side*.37f),r*sinf(a+side*.37f));
  }
  glEnd();
 }
 glPopMatrix();
}

/* Compact municipal cab-over on the van collision envelope. The side brooms
   deploy only in working gear. The side loader follows the pickup timer in curb_cart. */
static void postal_carton(float x,float y,float z){
 market_panel(x,y,z,.21f,.255f,.157f,.68f,.46f,.26f);
 market_panel(x,y+.255f,z,.21f,.004f,.025f,.86f,.65f,.37f);
 market_panel(x+.09f,y+.26f,z-.075f,.074f,.003f,.046f,.96f,.94f,.88f);
 for(int i=0;i<7;i++)
  market_panel(x+.055f+i*.009f,y+.263f,z-.08f,.002f,.001f,.024f,.11f,.11f,.12f);
 market_panel(x,y+.15f,z-.158f,.026f,.106f,.002f,.86f,.65f,.37f);
}

static void city_truck(struct gpu_scene *s,float day,int lamps,float travel,float age){
 int sweep=(lamps>>14)==5,mail=(lamps>>14)==6,live=lamps&8192;
 float r=sweep?.92f:.08f,g=sweep?.42f:.39f,b=sweep?.055f:.29f;
 if(mail){r=.86f;g=.89f;b=.91f;}
 body_finish(s,day,0);
 market_panel(0,.36f,0,.78f,.42f,2.62f,.14f,.17f,.18f);
 market_panel(0,.84f,1.72f,.98f,1.61f,.86f,.87f,.88f,.81f);
 market_panel(0,2.42f,1.71f,1.01f,.09f,.91f,r,g,b);
 market_panel(0,1.42f,2.59f,.90f,.88f,.018f,.08f,.17f,.21f);
 market_panel(0,.92f,2.6f,.52f,.38f,.024f,.12f,.15f,.17f);
 market_panel(0,.45f,2.58f,1.f,.26f,.12f,.23f,.26f,.29f);
 for(int i=0;i<4;i++)market_panel(0,.96f+i*.088f,2.63f,.49f,.023f,.01f,.57f,.58f,.55f);
 if(mail && live){
  market_panel(0,.78f,-.75f,.98f,.09f,1.53f,.29f,.32f,.35f);
  market_panel(0,.85f,.72f,.98f,1.81f,.06f,.39f,.43f,.45f);
  for(int i=-1;i<=1;i+=2){
   market_panel(.925f*i,.85f,-.75f,.055f,1.81f,1.53f,r,g,b);
   for(int j=0;j<2;j++){
    market_panel(.63f*i,1.33f+.55f*j,-.73f,.26f,.045f,1.41f,.35f,.41f,.49f);
    postal_carton(.64f*i,1.38f+.55f*j,-1.8f+.34f*j);
    postal_carton(.64f*i,1.38f+.55f*j,-.9f);
   }
  }
 }else market_panel(0,.85f,-.75f,.98f,sweep?1.28f:1.81f,1.53f,r,g,b);
 market_panel(0,sweep?2.13f:2.66f,-.75f,.91f,.085f,1.53f,.68f,.73f,.67f);
 if(mail){
  /* Roll-up door with centre latch, step and postal bands. */
  if(live){
   market_panel(0,2.47f,-2.32f,.94f,.19f,.07f,.59f,.64f,.69f);
  }else{
   market_panel(0,.78f,-2.32f,.87f,1.83f,.04f,.18f,.23f,.29f);
   for(int j=0;j<11;j++)
    market_panel(0,.82f+j*.156f,-2.37f,.81f,.146f,.022f,.77f,.80f,.82f);
   market_panel(0,1.58f,-2.40f,.83f,.14f,.02f,.03f,.16f,.41f);
   market_panel(0,1.76f,-2.40f,.83f,.054f,.02f,.83f,.11f,.08f);
   market_panel(0,.95f,-2.43f,.17f,.065f,.05f,.12f,.14f,.17f);
  }
  market_panel(0,.48f,-2.44f,.98f,.17f,.24f,.22f,.24f,.26f);
 }else if(sweep){
  market_panel(0,1.01f,-2.34f,.86f,.99f,.09f,.22f,.25f,.26f);
  for(int i=0;i<8;i++)market_panel(0,1.11f+i*.102f,-2.45f,.65f,.044f,.028f,.09f,.12f,.13f);
  market_panel(0,.24f,-.23f,.85f,.22f,.33f,.21f,.23f,.25f);
 }else{
  market_panel(0,1.03f,-2.34f,.94f,1.39f,.065f,.04f,.11f,.1f);
  glPushMatrix();glTranslatef(0,2.35f,-2.5f);glRotatef(-19,1,0,0);
  market_panel(0,-.52f,0,.94f,.83f,.11f,r,g,b);glPopMatrix();
  market_panel(0,.59f,-2.61f,.86f,.17f,.15f,.95f,.55f,.10f);
  for(int i=-1;i<=1;i+=2){
   market_panel(1.062f,.59f,i*.23f,.07f,2.12f,.06f,.17f,.20f,.22f);
   market_panel(1.136f,.65f,i*.23f,.018f,1.94f,.034f,.79f,.48f,.09f);
  }
 }
 for(int i=-1;i<=1;i+=2){
  market_panel(i*.99f,1.46f,1.76f,.012f,.83f,.65f,.09f,.18f,.21f);
  market_panel(i*.99f,1.1f,1.78f,.018f,.13f,.8f,r,g,b);
  market_panel(i*1.09f,1.82f,2.27f,.10f,.04f,.03f,.18f,.2f,.22f);
  market_panel(i*1.18f,1.66f,2.27f,.055f,.32f,.095f,.13f,.15f,.16f);
  rolling_wheel(i*.88f,.44f,1.76f,.17f,travel);
  rolling_wheel(i*.88f,.44f,-1.67f,.17f,travel);
  if(!sweep && !mail)rolling_wheel(i*.88f,.44f,-.73f,.17f,travel);
  if(mail){
   market_panel(i*.99f,1.58f,-.74f,.018f,.14f,1.52f,.03f,.16f,.41f);
   market_panel(i*.99f,1.76f,-.74f,.018f,.054f,1.52f,.83f,.11f,.08f);
   market_panel(i*1.01f,1.31f,-.65f,.022f,.79f,.63f,.025f,.13f,.32f);
   market_panel(i*1.04f,1.47f,-.65f,.018f,.48f,.43f,.99f,.98f,.92f);
   for(int j=-1;j<=1;j+=2){
    glPushMatrix();glTranslatef(i*1.063f,1.80f,-.65f+j*.20f);
    glRotatef(-j*30.f,1,0,0);
    market_panel(0,-.023f,0,.009f,.046f,.247f,.05f,.19f,.42f);
    glPopMatrix();
   }
   market_panel(i*.998f,1.30f,1.69f,.018f,.08f,.62f,.033f,.13f,.35f);
   market_panel(i*1.01f,1.04f,2.20f,.02f,.06f,.12f,.13f,.15f,.17f);
   market_panel(i*.91f,.76f,-2.42f,.11f,1.48f,.16f,.22f,.24f,.26f);
   continue;
  }
  market_panel(i*.99f,1.16f,-.74f,.02f,.11f,1.52f,.91f,.92f,.82f);
  for(int j=0;j<5;j++)market_panel(i*.99f,1.27f,.62f-j*.68f,.025f,sweep?.8f:1.34f,.035f,r*.75f,g*.75f,b*.75f);
  market_panel(i*.92f,.65f,-2.46f,.095f,sweep?1.4f:1.91f,.14f,r,g,b);
  if(sweep){
   glPushMatrix();glTranslatef(i*(live?1.06f:.85f),live?0:.14f,.67f);
   market_panel(0,.27f,0,.10f,.6f,.09f,.24f,.27f,.28f);
   glRotatef(live?i*age*380:0,0,1,0);
   market_body(0,.24f,0,.37f,.08f,.37f,.94f,.65f,.09f);
   for(int j=0;j<16;j++){
    glRotatef(22.5f,0,1,0);
    market_panel(0,.01f,.32f,.05f,.2f,.085f,.12f,.14f,.16f);
   }
   glPopMatrix();
  }
 }
 end_body_finish(s);
 for(int i=-1;i<=1;i+=2){
  float blink=fmodf(age,.82f)<.37f?1.f:.31f;
  float flash=lamps&(i<0?4:8)?1.f:.14f;
  market_panel(i*.943f,.94f,2.622f,.036f,.15f,.023f,flash,.52f*flash,.015f);
  if(!mail)market_panel(i*.71f,2.51f,1.71f,.17f,.12f,.11f,blink,.58f*blink,.025f);
  market_panel(i*.79f,.88f,2.61f,.14f,.18f,.02f,lamps&2?1.f:.72f,lamps&2?.97f:.74f,lamps&2?.8f:.69f);
  market_panel(i*.92f,.86f,-2.61f,.074f,.14f,.02f,lamps&1?1.f:.6f,.04f,.03f);
  market_panel(i*.92f,1.78f,-2.61f,.074f,.14f,.02f,flash,.55f*flash,.02f);
 }
}

static void heavy_vehicle(struct gpu_scene *s,float day,int kind,int lamps,float travel){
 body_finish(s,day,0);
 int bus=kind==11;
 if(bus){
  market_panel(0,.44f,0,1.24f,2.62f,5.8f,.22f,.43f,.57f);
  market_panel(0,1.48f,5.81f,1.10f,1.36f,.02f,.13f,.23f,.28f);
  for(int side=-1;side<=1;side+=2)for(int n=0;n<8;n++)
   market_panel(side*1.25f,1.62f,-4.93f+n*1.37f,.015f,1.1f,.61f,.15f,.24f,.27f);
  market_panel(0,3.07f,-2.f,.75f,.22f,1.5f,.65f,.66f,.62f);
 }else{
  market_panel(0,.60f,5.7f,1.22f,2.76f,1.75f,.53f,.22f,.15f);
  market_panel(0,1.79f,7.46f,1.03f,1.04f,.03f,.13f,.20f,.23f);
  market_panel(0,1.04f,-2.12f,1.28f,3.03f,5.68f,.74f,.75f,.72f);
  for(int n=0;n<21;n++)for(int side=-1;side<=1;side+=2)
   market_panel(side*1.29f,1.20f,-7.65f+n*.54f,.018f,2.66f,.028f,.59f,.60f,.58f);
 }
 for(int side=-1;side<=1;side+=2){
  for(int n=0;n<(bus?2:4);n++){
   float axle=bus?(n?3.7f:-3.4f):(float[]){6.2f,2.95f,-5.5f,-6.8f}[n];
   rolling_wheel(side*1.17f,.52f,axle,.24f,travel);
  }
 }
 end_body_finish(s);
 for(int side=-1;side<=1;side+=2){
  market_panel(side*.93f,.79f,bus?5.84f:7.49f,.19f,.14f,.025f,1.f,.94f,.78f);
  market_panel(side*.94f,.98f,bus?-5.84f:-7.83f,.17f,.14f,.025f,lamps&1?1.f:.6f,.035f,.025f);
 }
}

/* Hub heights and longitudinal axle positions in the shipped fleet meshes.
 * Slot order follows fleet_meshes.MODELS. The tractor has five axle groups. */
struct wheel_layout {float radius;int count;float axle[5];};
static const struct wheel_layout fleet_wheels[]={
 {.3967f,2,{-1.60315f,1.28884f}}, {.36f,2,{-1.85f,1.79f}},
 {.49f,2,{-3.731f,3.7884f}}, {.50f,5,{6.55f,3.38f,2.16f,-5.61f,-6.82f}},
 {.32f,2,{-1.449f,1.426f}}, {.37f,2,{-1.3986f,1.3764f}},
 {.32f,2,{-1.449f,1.426f}}, {.40f,2,{-1.72f,1.64f}},
 {.34f,2,{-1.39f,1.39f}}, {.30f,2,{-.72f,.70f}},
 {.32f,2,{-1.2537f,1.2338f}}, {.32f,2,{-1.5057f,1.4818f}},
 {.37f,2,{-1.6128f,1.5872f}}, {.37f,2,{-1.6191f,1.5934f}},
 {.315f,2,{-1.19f,1.21f}}
};
static int wheel_triangle(unsigned slot,unsigned material,const float *tri){
 const struct wheel_layout *w=&fleet_wheels[slot];
 if(slot==0){
  /* CarConcept has separate caliper, rotor, tire and rim materials. */
  if(material<17 || material>21)return -1;
  return tri[2]<0?0:1;
 }
 if(material!=0 && material!=15)return -1;
 for(int a=0;a<w->count;a++){
  int j=0;
  for(;j<3;j++){
   const float *v=tri+6*j;
   float y=v[1]-w->radius,z=v[2]-w->axle[a],r=w->radius+.002f;
   if(y*y+z*z>r*r || (slot==9?fabsf(v[0])>.085f:fabsf(v[0])<.45f))break;
  }
  if(j==3)return a;
 }
 return -1;
}

void pocket_scene_wheel_travel(void *ptr,const float *meters,unsigned count){
 struct gpu_scene *s=ptr;
 if(!s)return;
 s->wheel_count=meters && count<=96?count:0;
 if(s->wheel_count)memcpy(s->wheel_travel,meters,count*sizeof(float));
}

/* Small crossed, feathered puffs stay visible from either side of the hood. */
static void wreck_smoke(float age,float axle,float height){
 glPushAttrib(GL_CURRENT_BIT|GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT|GL_ENABLE_BIT);
 glDisable(GL_LIGHTING);glDisable(GL_CULL_FACE);glEnable(GL_BLEND);
 glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);
 for(int i=0;i<5;i++){
  float t=fmodf(age*.54f+i*.2f,1.f),y=height+1.85f*t,r=.13f+.45f*t;
  float x=.22f+t*.35f+sinf(age*.9f+t*4.f)*t*.21f,z=axle+.16f*t;
  for(int axis=0;axis<2;axis++){
   glBegin(GL_TRIANGLE_FAN);glColor4f(.28f,.27f,.26f,.42f*(1.f-t));glVertex3f(x,y,z);
   glColor4f(.40f,.39f,.37f,0.f);
   for(int k=0;k<=12;k++){float a=k*.523599f,d=r*cosf(a);glVertex3f(x+(axis?0.f:d),y+r*sinf(a),z+(axis?d:0.f));}
   glEnd();
  }
 }
 glPopAttrib();
}

static void detailed_vehicle(struct gpu_scene *s,unsigned slot,unsigned paint,int lamps){

 const GLfloat sun[]={-.45f,.85f,.35f,0}, ambient[]={.41f,.44f,.48f,1};
 const GLfloat sky[]={.92f,.88f,.82f,1}, shine[]={.76f,.79f,.84f,1}, dull[]={.06f,.06f,.06f,1};
 glPushAttrib(GL_ENABLE_BIT|GL_LIGHTING_BIT|GL_CURRENT_BIT);
 glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);
 glEnable(GL_LIGHTING);glEnable(GL_LIGHT0);glEnable(GL_NORMALIZE);glDisable(GL_CULL_FACE);
 glEnable(GL_COLOR_MATERIAL);glColorMaterial(GL_FRONT_AND_BACK,GL_AMBIENT_AND_DIFFUSE);
 glLightModelfv(GL_LIGHT_MODEL_AMBIENT,ambient);if(!s->fleet_program)glLightfv(GL_LIGHT0,GL_POSITION,sun);
 glLightfv(GL_LIGHT0,GL_DIFFUSE,sky);glLightfv(GL_LIGHT0,GL_SPECULAR,sky);
 glUseProgram(s->fleet_program);
 if(s->fleet_program)glUniform3f(s->turn_lamps,(lamps&4)!=0,(lamps&8)!=0,slot==9?.04f:.56f);
 glBindBuffer(GL_ARRAY_BUFFER,s->vehicle_mesh[slot]);
 glEnableClientState(GL_VERTEX_ARRAY);glEnableClientState(GL_NORMAL_ARRAY);glDisableClientState(GL_COLOR_ARRAY);
 glVertexPointer(3,GL_FLOAT,32,0);glNormalPointer(GL_FLOAT,32,(void *)12);
 glClientActiveTexture(GL_TEXTURE0);glEnableClientState(GL_TEXTURE_COORD_ARRAY);
 glTexCoordPointer(2,GL_FLOAT,32,(void *)24);
 unsigned first=0;
 for(unsigned m=0;m<29;m++){
  unsigned n=s->vehicle_groups[slot][m];if(!n)continue;
  int glossy=m==1||m==10||m==11||m==15||m==21;
  glMaterialfv(GL_FRONT_AND_BACK,GL_SPECULAR,glossy?shine:dull);
  glMaterialf(GL_FRONT_AND_BACK,GL_SHININESS,glossy?46.f:8.f);
  if(m==10||m==11)glColor3fv(fleet_paint[paint%10]);
  else if(m==1)glColor3f(.095f,.17f,.23f);
  else if(m==13)glColor3f(lamps&1?1.f:lamps&2?.68f:.42f,.025f,.025f);
  else if(m==12)glColor3f(.58f,.24f,.04f);
  else if(m==14)glColor3f(lamps&2?1.f:.69f,lamps&2?.97f:.75f,.78f);
  else if(m==15||m==21||m==17||m==9)glColor3f(.62f,.66f,.68f);
  else glColor3f(.065f,.07f,.076f);
  if(s->fleet_program)glUniform1i(s->fleet_finish,m);
  glDrawArrays(GL_TRIANGLES,first,n);first+=n;
 }
 glUseProgram(0);glPopClientAttrib();glPopAttrib();
}

/* Partition the existing painted mesh only while a hinge is moving. Both
 * passes use the same local coordinates for trim, glazing and paint. */
static void hinged_vehicle(struct gpu_scene *s,unsigned slot,unsigned paint,int lamps,float angle,float travel){
 if(s->fleet_program){
  float roll=travel/fleet_wheels[slot].radius;
  glUseProgram(s->fleet_program);glUniform2f(s->wheel_turn,cosf(roll),sinf(roll));
 }
 if(fabsf(angle)<.01f || !s->fleet_program){detailed_vehicle(s,slot,paint,lamps);return;}
 /* side skin, rear jamb, front hinge, roof rail in mesh coordinates */
 static const float jamb[][4]={
  {.89f,-.52f,1.12f,1.38f},{1.f,.68f,2.11f,2.51f},{1.24f,3.8f,5.25f,2.70f},
  {1.22f,3.9f,5.5f,3.10f},{.92f,-.25f,1.14f,1.43f},{.94f,-.25f,1.28f,1.66f},
  {.92f,-.25f,1.14f,1.43f},{.99f,-.32f,1.30f,1.82f},{.91f,-.38f,1.36f,1.44f},
  {0,0,.45f,0},{.86f,-.25f,1.17f,1.46f},{.92f,-.25f,1.21f,1.49f},
  {1.01f,-.25f,1.42f,1.81f},{.99f,-.25f,1.74f,1.75f},{.69f,-.33f,.70f,1.50f}};
 const float *b=jamb[slot];float hinge=angle>0?-b[0]:b[0];
 int mode=slot==9?2:1;
 glUseProgram(s->fleet_program);
 glUniform4f(s->part_bounds,hinge,b[1],b[2],b[3]);glUniform1i(s->part_pass,-mode);
 detailed_vehicle(s,slot,paint,lamps);
 glPushMatrix();glTranslatef(hinge,0,b[2]);glRotatef(angle,0,1,0);glTranslatef(-hinge,0,-b[2]);
 glUseProgram(s->fleet_program);glUniform1i(s->part_pass,mode);
 detailed_vehicle(s,slot,paint,lamps);
 if(slot!=9){
  float side=hinge<0?-1.f:1.f;
  float card=hinge-side*.065f,mid=(b[1]+b[2])*.5f,half=(b[2]-b[1])*.46f;
  market_panel(card,.45f,mid,.023f,.44f,half,.16f,.17f,.18f);
  market_panel(card-side*.037f,.68f,mid,.035f,.045f,half*.53f,.24f,.25f,.26f);
 }
 glPopMatrix();glUseProgram(s->fleet_program);glUniform1i(s->part_pass,0);glUseProgram(0);
}

void pocket_scene_vehicle_motion(void *ptr,int index,float fork,float bank,float door,float phase){
 struct gpu_scene *s=ptr;
 if(s){s->motion_actor=index;s->fork_angle=fork;s->bank_angle=bank;s->door_angle=door;s->pedal_phase=phase;}
}

/* The stair opening and furniture footprints correspond to CabinWalk. */
/* Steel deckheads need an underside when viewed from the car deck. */
static void ferry_deck(float x,float y,float z,float w,float h,float d){
 market_panel(x,y,z,w,h,d,.31f,.40f,.35f);
 glColor3f(.75f,.77f,.71f);glBegin(GL_QUADS);
 glVertex3f(x-w,y,z-d);glVertex3f(x+w,y,z-d);
 glVertex3f(x+w,y,z+d);glVertex3f(x-w,y,z+d);glEnd();
}

static void ferry_passenger_cabin(void){
 const float floor=6.4f;
 /* Port stairwell, with a landing outside the aft end of the opening. */
 ferry_deck(2.5f,5.9f,0,6.f,.5f,31.f);
 ferry_deck(-7.5f,5.9f,0,1.f,.5f,31.f);
 ferry_deck(-5.f,5.9f,-26.5f,1.5f,.5f,4.5f);
 ferry_deck(-5.f,5.9f,8.5f,1.5f,.5f,22.5f);
 for(int i=0;i<24;i++){
  float top=2.3f+(i+1)*4.1f/24, z=-14.f-(i+.5f)/3;
  market_panel(-5.f,top-.18f,z,1.49f,.18f,.167f,.42f,.44f,.43f);
  market_panel(-5.f,top,z+.13f,1.49f,.009f,.032f,.92f,.73f,.22f);
 }
 for(int side=-1;side<=1;side+=2){
  float x=-5.f+side*1.44f;
  for(int n=0;n<=4;n++)
   market_panel(x,2.3f+n*1.025f,-14.f-n*2.f,.035f,.94f,.035f,.75f,.77f,.72f);
  glPushMatrix();glTranslatef(x,5.27f,-18.f);glRotatef(27.14f,1,0,0);
  market_panel(0,0,0,.049f,.075f,4.5f,.83f,.66f,.30f);glPopMatrix();
 }
 /* Sills and narrow window mullions leave sight lines to the Sound. */
 for(int side=-1;side<=1;side+=2){
  float x=side*7.65f;
  market_panel(x,floor,0,.12f,.76f,27.f,.82f,.83f,.77f);
  market_panel(x,8.75f,0,.12f,.35f,27.f,.82f,.83f,.77f);
  for(int n=-9;n<=9;n++)market_panel(x,7.16f,n*3.f,.12f,1.6f,.08f,.71f,.73f,.67f);
  market_panel(0,floor,side*26.95f,7.7f,.78f,.10f,.79f,.81f,.76f);
  for(int n=-3;n<=3;n++)market_panel(n*2.4f,7.18f,side*26.95f,.08f,1.92f,.10f,.74f,.76f,.72f);
 }
 glBegin(GL_QUADS);glColor3f(.82f,.83f,.77f);
 glVertex3f(-7.7f,9.09f,-27);glVertex3f(7.7f,9.09f,-27);
 glVertex3f(7.7f,9.09f,27);glVertex3f(-7.7f,9.09f,27);glEnd();
 for(int n=-4;n<=4;n++)market_panel(0,9.02f,n*5.4f,1.02f,.05f,.18f,.99f,.94f,.78f);
 /* Window booths, with a pedestal table between opposing upholstered benches. */
 for(int n=0;n<4;n++){
  float z=-7.f+n*7.f;
  market_panel(-4.6f,floor,z,.10f,.73f,.15f,.39f,.42f,.42f);
  market_panel(-4.6f,7.13f,z,1.14f,.07f,.52f,.71f,.52f,.33f);
  market_panel(-5.39f,7.20f,z,.13f,.17f,.055f,.58f,.65f,.63f);
  market_panel(-5.39f,7.37f,z,.10f,.032f,.02f,.95f,.91f,.81f);
  for(int side=-1;side<=1;side+=2){
   market_panel(-4.6f,floor,z+side*1.29f,1.10f,.38f,.34f,.30f,.33f,.32f);
   market_panel(-4.6f,6.78f,z+side*1.29f,1.20f,.13f,.41f,.14f,.40f,.41f);
   market_panel(-4.6f,6.86f,z+side*1.67f,1.20f,.59f,.085f,.13f,.33f,.36f);
  }
 }
 /* Individual lounge chairs on open frames across the central aisle. */
 for(int col=0;col<2;col++)for(int row=0;row<8;row++){
  float x=3.3f+2.3f*col,z=-6.f+row*3.f;
  for(int side=-1;side<=1;side+=2){
   market_panel(x+side*.31f,floor,z,.045f,.41f,.30f,.50f,.54f,.53f);
   market_panel(x+side*.39f,6.92f,z,.045f,.07f,.31f,.44f,.32f,.22f);
  }
  market_panel(x,6.81f,z,.37f,.11f,.35f,.24f,.36f,.50f);
  market_panel(x,6.9f,z-.32f,.37f,.66f,.08f,.21f,.31f,.44f);
 }
 /* Galley service counter, prep bench, coffee urns and a hot-food case. */
 market_panel(-5.f,floor,20.f,2.35f,.89f,.55f,.56f,.37f,.24f);
 market_panel(-5.f,7.29f,20.f,2.43f,.075f,.62f,.76f,.77f,.72f);
 market_panel(-5.f,floor,25.f,2.38f,.93f,.52f,.51f,.55f,.56f);
 market_panel(-5.f,7.33f,25.f,2.45f,.06f,.57f,.80f,.81f,.78f);
 for(int k=0;k<2;k++){
  float x=-6.7f+k*.46f;
  market_body(x,7.72f,20.f,.18f,.32f,.18f,.57f,.61f,.62f);
  market_panel(x,7.48f,19.80f,.035f,.075f,.07f,.14f,.16f,.16f);
 }
 for(int k=0;k<2;k++)
  market_panel(-4.65f+k*.74f,7.38f,20.f,.31f,.07f,.33f,.62f,.37f,.18f);
 for(int k=0;k<2;k++)market_panel(-5.1f+k*1.66f,7.36f,20.f,.03f,.53f,.36f,.62f,.65f,.64f);
 market_panel(-4.27f,7.88f,20.f,.89f,.05f,.40f,.81f,.82f,.76f);
 /* Prep sink with inset bowl and faucet, and the galley range and hood. */
 market_panel(-6.32f,7.391f,25.f,.52f,.012f,.34f,.28f,.34f,.35f);
 market_panel(-6.32f,7.404f,25.f,.41f,.004f,.25f,.41f,.47f,.47f);
 market_panel(-6.32f,7.39f,25.39f,.035f,.30f,.035f,.68f,.72f,.72f);
 market_panel(-6.32f,7.66f,25.26f,.035f,.045f,.15f,.76f,.79f,.77f);
 market_panel(-3.64f,7.39f,25.f,.61f,.045f,.37f,.18f,.22f,.23f);
 for(int k=0;k<2;k++)
  market_body(-3.94f+k*.60f,7.45f,25.f,.20f,.025f,.20f,.10f,.13f,.14f);
 market_panel(-3.64f,8.45f,25.f,.83f,.21f,.54f,.62f,.67f,.66f);
 market_panel(-3.64f,8.66f,25.f,.37f,.44f,.34f,.54f,.59f,.59f);
 for(int k=0;k<4;k++){
  float x=-7.04f+k*1.02f;
  market_panel(x,6.50f,24.46f,.47f,.69f,.025f,.49f,.54f,.54f);
  market_panel(x,7.04f,24.42f,.12f,.025f,.032f,.25f,.28f,.28f);
 }

}

/* The paired loading aprons are nearly square across the bow. Stations are
 * fractions of half-length and half-beam, mirrored at the other end. */
static void ferry_shell(float length,float beam){
 static const float station[][2]={{0,1},{.54f,1},{.73f,.97f},{.87f,.86f},{.96f,.69f},{1,.56f}};
 static const float frame[][5]={{-.85f,.86f,.065f,.085f,.086f},
  {.92f,1,.095f,.12f,.12f},{1.12f,1.015f,.18f,.20f,.19f},
  {1.44f,1.015f,.065f,.082f,.08f},{1.55f,1,.035f,.32f,.19f},{2.30f,1,.88f,.86f,.77f}};
 for(int end=-1;end<=1;end+=2){
  for(int i=0;i<5;i++){
   float za=end*length*station[i][0],zb=end*length*station[i+1][0];
   float a=beam*station[i][1],b=beam*station[i+1][1];
   glBegin(GL_QUADS);glColor3f(.32f,.34f,.32f);
   glVertex3f(-a,2.3f,za);glVertex3f(a,2.3f,za);glVertex3f(b,2.3f,zb);glVertex3f(-b,2.3f,zb);
   for(int tier=0;tier<5;tier++){
    const float *lo=frame[tier],*hi=frame[tier+1];
    for(int side=-1;side<=1;side+=2){
     float light=side<0?.87f:1.f;
     glColor3f(lo[2]*light,lo[3]*light,lo[4]*light);
     glVertex3f(side*a*lo[1],lo[0],za);glVertex3f(side*b*lo[1],lo[0],zb);
     glVertex3f(side*b*hi[1],hi[0],zb);glVertex3f(side*a*hi[1],hi[0],za);
    }
    if(i==4){
     glColor3f(lo[2],lo[3],lo[4]);
     glVertex3f(-b*lo[1],lo[0],zb);glVertex3f(b*lo[1],lo[0],zb);
     glVertex3f(b*hi[1],hi[0],zb);glVertex3f(-b*hi[1],hi[0],zb);
    }
   }
   glEnd();
  }
 }
}

/* Chamfered bridge wings with forward-raked glass, separated by mullions. */
static void ferry_pilothouse(float z,float w,int end){
 static const float ring[][2]={{-.70f,1},{.70f,1},{1,.58f},{1,-.6f},
                                {.70f,-1},{-.70f,-1},{-1,-.6f},{-1,.58f},{-.70f,1}};
 for(int i=0;i<8;i++){
  float ax=w*ring[i][0],az=3.6f*ring[i][1],bx=w*ring[i+1][0],bz=3.6f*ring[i+1][1];
  glBegin(GL_QUADS);
  for(int row=0;row<3;row++){
   float y=row==0?11.85f:row==1?12.85f:14.1f;
   float top=row==0?12.85f:row==1?14.1f:14.4f;
   float low=row==2?1.05f:1.f,high=row==0?1.f:1.05f;
   if(row==1)glColor3f(.13f+.03f*fabsf(ring[i][0]),.25f,.30f);
   else glColor3f(.88f,.87f,.79f);
   glVertex3f(ax*low,y,z+az*low);glVertex3f(bx*low,y,z+bz*low);
   glVertex3f(bx*high,top,z+bz*high);glVertex3f(ax*high,top,z+az*high);
  }
  glEnd();
  for(int n=0;n<3;n++){
   float t=n/3.f;
   market_panel((ax+(bx-ax)*t)*1.035f,12.84f,z+(az+(bz-az)*t)*1.035f,.066f,1.27f,.066f,.85f,.86f,.79f);
  }
 }
 glColor3f(.095f,.34f,.23f);glBegin(GL_TRIANGLE_FAN);glVertex3f(0,14.95f,z);
 for(int i=0;i<=8;i++)glVertex3f(w*1.05f*ring[i][0],14.4f,z+3.78f*ring[i][1]);
 glEnd();
 market_panel(0,14.4f,z,.115f,5.10f,.115f,.76f,.78f,.74f);
 market_panel(0,18.0f,z,1.18f,.10f,.075f,.52f,.56f,.54f);
 for(int i=0;i<7;i++){
  float y=18.0f+.14f*i;
  if(i%2)glColor3f(.89f,.85f,.77f);else glColor3f(.61f,.15f,.16f);
  glBegin(GL_QUADS);glVertex3f(0,y,z);glVertex3f(.15f,y-.2f,z-1.6f*end);
  glVertex3f(.15f,y-.06f,z-1.6f*end);glVertex3f(0,y+.14f,z);glEnd();
 }
 glColor3f(.12f,.20f,.33f);glBegin(GL_QUADS);
 glVertex3f(.015f,18.5f,z);glVertex3f(.094f,18.4f,z-.72f*end);
 glVertex3f(.094f,18.94f,z-.72f*end);glVertex3f(.015f,19.0f,z);glEnd();
 market_panel(0,16.42f,z,.88f,.13f,.13f,.89f,.88f,.80f);
 market_panel(.64f,14.4f,z-.5f,.035f,2.4f,.035f,.38f,.39f,.37f);
}

static void docked_ferry(int hull,float length){
 /* Half-beams (metres). Half-length is supplied by the sailing so the
  * mooring, vehicle transfer and rendered hull all use the same apron. */
 const float beam=hull==1?13.25f:hull==2?10.08f:hull==3?12.f:13.72f;

 float house=length*(hull==2?.75f:.85f);
 float bridge_station=house*(hull==2?.84f:hull==3?.78f:.82f);
 ferry_shell(length,beam);
 ferry_passenger_cabin();
 for(int side=-1;side<=1;side+=2){
  float x=side*(beam-.55f);
  market_panel(x,2.3f,0,.18f,1.12f,house,.90f,.89f,.81f);
  market_panel(x,5.4f,0,.20f,.65f,house,.90f,.89f,.81f);
  int bays=(int)(house/3.f);
  for(int i=-bays;i<=bays;i++)
   market_panel(x,3.42f,house*i/bays,.17f,1.98f,.31f,.88f,.87f,.80f);
  market_panel(x,6.08f,0,.18f,.53f,house,.10f,.30f,.22f);
  for(int i=-bays;i<=bays;i++){
   float z=house*i/bays;
   market_panel(x,6.61f,z,.038f,.83f,.038f,.76f,.77f,.70f);
  }
  for(int rail=1;rail<=2;rail++)market_panel(x,6.61f+.4f*rail,0,.036f,.05f,house,.79f,.79f,.72f);
  market_panel(side*(beam+7.7f)*.5f,5.91f,0,(beam-7.7f)*.5f,.25f,house,.64f,.67f,.60f);
  /* Clerestory above the main passenger saloon. */
  market_panel(side*5.55f,9.4f,0,.15f,.66f,house*.78f,.92f,.90f,.82f);
  market_panel(side*5.55f,10.06f,0,.15f,1.14f,house*.78f,.17f,.29f,.31f);
  for(float z=-house*.78f;z<=house*.78f;z+=1.65f)
   market_panel(side*5.71f,10.06f,z,.045f,1.14f,.085f,.88f,.87f,.81f);
  market_panel(0,9.35f,side*house*.78f,5.6f,1.85f,.12f,.87f,.86f,.78f);
  float bz=side*bridge_station;
  market_panel(0,9.4f,bz,4.2f,2.45f,3.25f,.86f,.86f,.79f);
  market_panel(0,11.75f,bz,5.05f,.19f,4.15f,.28f,.42f,.33f);
  ferry_pilothouse(bz,hull==2?3.3f:4.4f,side);
  if(hull==2){
   /* High solid end towers above the open ramps on the 64-car ferry. */
   for(int face=-1;face<=1;face+=2){
    glColor3f(.88f,.87f,.81f);glBegin(GL_QUADS);
    glVertex3f(face*8.65f,2.3f,side*length*.88f);
    glVertex3f(face*9.7f,2.3f,side*length*.47f);
    glVertex3f(face*9.7f,9.35f,side*length*.47f);
    glVertex3f(face*8.65f,9.35f,side*length*.83f);glEnd();
   }
  }
  /* Outer passenger promenade and the sloping steel screens at the aprons. */
  float rail=beam-1.15f;
  market_panel(side*rail,6.62f,0,.12f,.79f,house,.89f,.88f,.82f);
  market_panel(side*rail,8.84f,0,.14f,.38f,house,.90f,.89f,.82f);
  for(int j=-bays*2;j<=bays*2;j++)
   market_panel(side*rail,7.41f,j*house/(bays*2),.10f,1.43f,.09f,.84f,.85f,.80f);
  market_panel(side*(rail+7.7f)*.5f,9.1f,0,(rail-7.7f)*.5f,.2f,house,.52f,.59f,.54f);
  for(int end=-1;end<=1;end+=2){
   glBegin(GL_QUADS);glColor3f(.84f,.85f,.80f);
   glVertex3f(side*(beam-.55f),2.3f,end*house*.94f);
   glVertex3f(side*(beam*.69f),2.3f,end*length*.94f);
   glVertex3f(side*(beam*.72f),6.62f,end*length*.91f);
   glVertex3f(side*(beam-.55f),6.62f,end*house*.94f);
   glEnd();
  }
  for(int i=0;i<5;i++)
   market_body(side*5.9f,11.78f,house*(.32f+i*.055f),.42f,.40f,.92f,.87f,.85f,.73f);
  for(float z=-length+3;z<length-2;z+=4)
   market_panel(side*2.f,2.306f,z,.05f,.01f,.95f,.82f,.70f,.36f);
 }
 /* A single exhaust casing and black uptake crown mark the centerline. */
 float funnel=hull<=1?4.55f:2.72f;
 market_panel(0,11.88f,0,1.82f,2.15f,funnel,.87f,.87f,.82f);
 market_panel(0,12.12f,0,1.84f,.50f,funnel+.015f,.05f,.35f,.22f);
 market_panel(0,14.03f,0,1.83f,.62f,funnel,.08f,.10f,.09f);
 for(int i=-1;i<=1;i++)market_panel(0,14.65f,i*funnel*.61f,.48f,.52f,.43f,.13f,.15f,.14f);
 market_panel(0,9.1f,0,8.05f,.31f,house*.87f,.23f,.37f,.28f);
 market_panel(0,11.2f,0,5.85f,.68f,bridge_station+1.0f,.72f,.74f,.66f);
}

/* Twin fine hulls, low forward saloon, raised wheelhouse and open aft bike deck. */
static void passenger_catamaran(void){
 for(int side=-1;side<=1;side+=2){
  market_body(side*3.22f,.34f,0,1.12f,1.9f,19.5f,.11f,.24f,.37f);
  for(int post=0;post<6;post++)
   market_panel(side*4.12f,2.3f,-15.f+post*2.2f,.055f,1.f,.06f,.8f,.84f,.82f);
  market_panel(side*4.12f,2.62f,-9.6f,.04f,.05f,6.f,.55f,.64f,.65f);
  market_panel(side*4.14f,3.28f,-9.6f,.07f,.08f,6.f,.17f,.27f,.33f);
 }
 market_panel(0,1.92f,0,4.25f,.38f,15.7f,.42f,.47f,.47f);
 market_panel(0,2.3f,13.9f,4.f,2.6f,.10f,.85f,.88f,.86f);
 for(int side=-1;side<=1;side+=2){
  /* Open center door from the aft deck into the saloon aisle. */
  market_panel(side*2.55f,2.3f,-4.f,1.45f,2.6f,.10f,.85f,.88f,.86f);
  market_panel(side*2.55f,3.18f,-4.12f,1.05f,1.1f,.035f,.15f,.31f,.36f);
  market_panel(side*2.55f,3.26f,-4.17f,.035f,.95f,.015f,.65f,.71f,.70f);
  market_panel(side*3.95f,2.3f,4.95f,.10f,.90f,9.f,.84f,.87f,.84f);
  for(int row=0;row<5;row++){
   float z=-1.7f+row*3.15f;
   market_panel(side*2.52f,2.3f,z,.12f,.43f,.23f,.31f,.33f,.34f);
   market_panel(side*2.52f,2.73f,z,.92f,.16f,.46f,.13f,.36f,.39f);
   market_panel(side*2.52f,2.85f,z-.44f,.92f,.72f,.10f,.16f,.39f,.43f);
  }
  market_panel(side*3.92f,3.22f,4.95f,.06f,.06f,9.f,.91f,.75f,.31f);
 }
 for(int z=-15;z<=13;z++)
  market_panel(0,2.301f,z,3.93f,.003f,.013f,.35f,.40f,.40f);
 market_panel(0,4.64f,-4.f,1.10f,.26f,.10f,.84f,.87f,.85f);
 glColor3f(.72f,.74f,.70f);
 glBegin(GL_QUADS);
 glVertex3f(-4,4.9f,-4.05f);glVertex3f(4,4.9f,-4.05f);
 glVertex3f(4,4.9f,14);glVertex3f(-4,4.9f,14);glEnd();
 market_panel(0,4.9f,4.95f,4.16f,.26f,9.2f,.13f,.37f,.48f);
 market_panel(0,5.16f,9.f,2.5f,1.7f,3.3f,.88f,.88f,.84f);
 market_panel(0,5.75f,12.32f,2.25f,.8f,.04f,.14f,.26f,.32f);
 for(int side=-1;side<=1;side+=2)
  for(int z=-3;z<14;z+=2)
   market_panel(side*4.02f,3.1f,z,.035f,1.25f,.82f,.15f,.29f,.37f);
 market_panel(0,2.3f,-15.5f,4.15f,1.f,.08f,.85f,.86f,.83f);
 for(int i=-2;i<=2;i++)
  market_panel(i*.8f,2.3f,-13.9f,.04f,.54f,.65f,.55f,.59f,.58f);
}

#include "market_person.h"

/* A draped waterproof bib bridges the thighs and wraps the hips. */
static void fishmonger_apron(void){
 static const float cut[][3]={{.56f,.184f,.177f},{.71f,.197f,.170f},{.90f,.211f,.165f},
   {1.04f,.199f,.157f},{1.14f,.161f,.158f},{1.31f,.136f,.158f}};
 for(int j=0;j<5;j++){
  glBegin(GL_QUAD_STRIP);
  for(int i=-12;i<=12;i++){
   float t=(float)i/12.f;
   for(int k=j;k<=j+1;k++){
    float fold=.009f*cosf(t*16.f+.7f*k)*(1.f-.14f*k);
    float light=.85f+.11f*cosf(t*15.f+.7f*k)-.13f*t;
    glColor3f(.84f*light,.40f*light,.13f*light);
    glVertex3f(cut[k][1]*t,cut[k][0]+.01f*t*t,cut[k][2]+fold-.083f*t*t);
   }
  }
  glEnd();
 }
 for(int side=-1;side<=1;side+=2){
  glBegin(GL_QUAD_STRIP);glColor3f(.43f,.27f,.14f);
  for(int k=0;k<=18;k++){
   float a=3.14159265f*k/18.f;
   for(int e=0;e<2;e++)glVertex3f(side*(.105f+.025f*e),1.30f+.17f*sinf(a),.157f*cosf(a)+.012f);
  }
  glEnd();
 }
}

/* Paper-wrapped stems in a cross-body market tote. */
static void market_flowers(void){
 glColor3f(.46f,.32f,.21f);glBegin(GL_QUAD_STRIP);
 for(int j=0;j<=16;j++){
  float a=j*3.14159265f/16.f,x=-.19f+.086f*cosf(a),y=.93f+.13f*sinf(a);
  glVertex3f(x-.009f,y,.15f);glVertex3f(x+.009f,y,.15f);
 }
 glEnd();
 market_body(-.19f,.83f,.14f,.115f,.17f,.08f,.70f,.52f,.33f);
 for(int j=0;j<9;j++){
  float a=j*2.40f,x=-.21f+.075f*cosf(a),z=.16f+.067f*sinf(a),y=1.03f+.035f*cosf(a*3);
  glColor3f(.21f,.36f,.15f);glBegin(GL_LINES);glVertex3f(-.19f,.93f,.15f);glVertex3f(x,y,z);glEnd();
  for(int k=0;k<5;k++){
   float angle=k*1.2566f;
   market_body(x+.019f*cosf(angle),y,z+.019f*sinf(angle),.017f,.012f,.017f,.93f,j%3?.42f:.73f,.54f);
  }
 }
}

/* Cross sections of a beagle from rump through withers, throat, brow and muzzle.
   Catmull-Rom interpolation keeps the neck continuous with the rib cage. */
static void hound_coat(void){
 static const float rings[][4]={{-.35f,.42f,.012f,.03f},{-.30f,.40f,.093f,.12f},
  {-.21f,.38f,.12f,.15f},{-.09f,.39f,.105f,.12f},{.06f,.39f,.129f,.16f},
  {.15f,.42f,.119f,.17f},{.19f,.50f,.091f,.135f},{.220f,.57f,.096f,.108f},
  {.27f,.57f,.090f,.093f},{.31f,.54f,.070f,.056f},{.384f,.54f,.054f,.044f},{.406f,.54f,.038f,.034f}};
 for(int j=0;j<33;j++){
  glBegin(GL_QUAD_STRIP);
  for(int k=0;k<=28;k++){
   float a=k*6.2831853f/28.f,up=cosf(a),side=sinf(a);
   for(int e=0;e<2;e++){
    int n=(j+e)/3;if(n>10)n=10;
    float t=(j+e)/3.f-n,v[4];
    for(int m=0;m<4;m++){
     float p=rings[n?n-1:0][m],q=rings[n][m],r=rings[n+1][m],s=rings[n<10?n+2:11][m];
     v[m]=q+.5f*t*((r-p)+t*((2*p-5*q+4*r-s)+t*(3*q-p-3*r+s)));
    }
    float light=.79f+.16f*up+.10f*side;
    int white=up<-.52f || (v[0]>.30f && (fabsf(side)<.28f || up<.55f));
    int saddle=v[0]<.145f && up>.02f+.23f*sinf(9*v[0]+side);
    glColor3f(light*(white?.94f:saddle?.17f:.76f),light*(white?.89f:saddle?.14f:.45f),
              light*(white?.78f:saddle?.13f:.23f));
    glVertex3f(side*v[2],v[1]+up*v[3],v[0]);
   }
  }
  glEnd();
 }
}

static void plaza_dog(float phase){
 hound_coat();
 market_body(0,.556f,.402f,.043f,.027f,.024f,.105f,.085f,.075f);
 for(int side=-1;side<=1;side+=2){
  market_body(side*.073f,.590f,.307f,.016f,.017f,.016f,.12f,.085f,.05f);
  market_body(side*.078f,.597f,.319f,.004f,.004f,.004f,.93f,.91f,.82f);
  glPushMatrix();glTranslatef(side*.086f,.596f,.221f);
  glRotatef(13.f+6.f*sinf(phase),1,0,0);
  market_body(side*.012f,-.074f,-.015f,.032f,.116f,.069f,.40f,.22f,.12f);glPopMatrix();
  for(int end=-1;end<=1;end+=2){
   float stride=side*end*sinf(phase);
   glPushMatrix();glTranslatef(side*.084f,.36f,end*.193f);
   glRotatef(20.f*stride-(end<0?18.f:0.f),1,0,0);
   market_body(0,-.074f,0,end<0?.067f:.040f,.115f,end<0?.084f:.049f,.68f,.40f,.22f);
   glTranslatef(0,-.156f,0);
   glRotatef((end<0?29.f:0.f)-17.f*fmaxf(0,side*end*cosf(phase)),1,0,0);
   market_body(0,-.078f,0,.029f,.103f,.034f,.89f,.83f,.70f);
   market_body(0,-.168f,.017f,.038f,.026f,.059f,.93f,.88f,.78f);glPopMatrix();
  }
 }
 glPushMatrix();glTranslatef(0,.44f,-.287f);glRotatef(18.f*sinf(phase),0,1,0);
 glRotatef(-52.f,1,0,0);market_body(0,.084f,0,.033f,.12f,.039f,.66f,.39f,.20f);
 glRotatef(18.f,1,0,0);market_body(0,.19f,-.019f,.021f,.070f,.024f,.93f,.90f,.79f);glPopMatrix();
}

/* Head-local coordinates are measured from the posed scalp vertex, +Z forward. */
static void market_headwear(unsigned style,const float *color){
 const float tau=6.2831853f;
 int cap=style==1,loose=style==4;
 for(int row=0;row<12;row++){
  glBegin(GL_QUAD_STRIP);
  for(int i=0;i<=48;i++){
   float a=tau*i/48.f,front=cosf(a),side=sinf(a);
   for(int j=row;j<=row+1;j++){
    float u=j/12.f;
    float edge=cap?1.56f-.09f*front:1.86f-.69f*front+.07f*sinf(3*a);
    float t=u*edge;
    float flow=18.f*a+2.f*u+1.6f*sinf(3.f*a+3.f*u);
    float strand=cosf(flow),ripple=style==2?.037f:.016f;
    float r=sinf(t)*(1.f+(cap?0:ripple*strand)*u);
    float drape=fminf(1.f,fmaxf(0.f,(.73f-front)*1.6f));
    float fall=loose?(.29f-.045f*front+.018f*cosf(5*a))*drape*u*u*u:0;
    if(loose)r+=.09f*drape*u*u*sinf(8*u+2*a);
    float light=.77f+.16f*cosf(t)+.13f*side+.07f*front;
    if(cap)light*=1.f-.17f*powf(fmaxf(0,cosf(6*a)),12.f);
    else light+=.13f*strand*u+.09f*cosf(2*flow+.6f)*u;
    glColor3f(color[0]*light,color[1]*light,color[2]*light);
    glVertex3f((cap?.097f:.092f)*r*side*(1.f+fall),
               -.089f+(cap?.110f:style==5?.095f:.106f)*cosf(t)-fall,
               -.012f+.119f*r*front-fall*.31f);
   }
  }
  glEnd();
 }
 if(cap){
  /* A crescent visor joins the forehead band and dips at the temples. */
  glBegin(GL_QUAD_STRIP);
  for(int i=-12;i<=12;i++){
   float a=i*.095f,c=cosf(a),x=.097f*sinf(a),y=-.083f-.013f*(1-c);
   glColor3f(color[0]*.76f,color[1]*.76f,color[2]*.76f);
   glVertex3f(x,y,.116f*c-.012f);
   glVertex3f(x*1.12f,y-.009f,.116f*c-.012f+.068f*(c-.415f));
  }
  glEnd();
 }
}

/* Continuous swept locks, with three interleaved ridges for plaited hair. */
static void market_tied_hair(unsigned style,const float *color,float gait){
 int bun=style==3,braid=style==6||style==8,twin=style>=7;
 for(int lock=0;lock<(twin?2:1);lock++){
  float side=twin?(lock?1.f:-1.f):0.f;
  for(int row=0;row<24;row++){
   glBegin(GL_QUAD_STRIP);
   for(int i=0;i<=18;i++){
    float a=i*6.2831853f/18.f;
    for(int j=row;j<=row+1;j++){
     float u=j/24.f,twist=3*a+u*32.f;
     float r=bun?.063f*sqrtf(fmaxf(0,1-(2*u-1)*(2*u-1))):
             (.034f-.028f*u)*(1.f+(braid?.21f*cosf(twist):.05f*cosf(6*a+3*u)));
     float y=bun?-.012f-.104f*u:-.09f-(twin?.28f:.34f)*u;
     float z=bun?-.116f:-.111f-.066f*u+.013f*gait*u*u;
     float x=side*(.073f+.044f*sinf(2.2f*u))+.011f*gait*u*u;
     float light=.8f+.16f*sinf(a)+.15f*cosf(bun?6*a+u*31:braid?twist:7*a+u*4);
     if(!bun && j==21)light*=.38f;
     glColor3f(color[0]*light,color[1]*light,color[2]*light);
     glVertex3f(x+r*sinf(a),y,z+r*cosf(a));
    }
   }
   glEnd();
  }
 }
}

/* Common hull stations, from transom to stem. Beam and sheer vary by craft. */
static void marina_craft(int kind,float heel,float paint){
 int sail=kind==37,ski=kind==38,runabout=kind==56;
 float length=ski?1.55f:sail?4.8f:runabout?3.8f:7.0f,beam=ski?.61f:sail?1.46f:runabout?1.14f:2.10f;
 float depth=ski?.40f:sail?.83f:runabout?.61f:1.15f;
 static const float widths[]={.69f,.94f,1.f,.86f,.53f,.02f};
 glRotatef(heel,0,0,1);
 for(int j=0;j<5;j++){
  for(int side=-1;side<=1;side+=2){
   glBegin(GL_QUAD_STRIP);
   for(int e=0;e<2;e++){
    int k=j+e;
    float z=(k*.4f-1.f)*length,w=widths[k]*beam*side;
    float sheer=depth*(.82f+.22f*fabsf(k-2.f)/3.f);
    glColor3f(.18f,.28f,.34f);glVertex3f(w*.43f,-depth*.38f,z);
    glColor3f(ski?.86f:.83f,ski?.39f:.85f,ski?.09f:.88f);glVertex3f(w,sheer,z);
   }
   glEnd();
  }
  glBegin(GL_QUAD_STRIP);glColor3f(.65f,.58f,.46f);
  for(int e=0;e<2;e++){
   int k=j+e;float y=depth*(.82f+.22f*fabsf(k-2.f)/3.f);
   for(int side=-1;side<=1;side+=2)glVertex3f(side*widths[k]*beam,y,(k*.4f-1.f)*length);
  }
  glEnd();
 }
 glColor3f(.35f,.42f,.46f);glBegin(GL_QUADS);
 glVertex3f(-beam*.69f,depth*.97f,-length);glVertex3f(beam*.69f,depth*.97f,-length);
 glVertex3f(beam*.30f,-depth*.38f,-length);glVertex3f(-beam*.30f,-depth*.38f,-length);glEnd();
 if(ski){
  if(paint<0){
   market_body(0,1.08f,-.18f,.23f,.36f,.22f,.84f,.36f,.12f);
   market_body(0,1.57f,-.12f,.15f,.19f,.15f,.62f,.43f,.32f);
   for(int side=-1;side<=1;side+=2){
    market_body(side*.28f,.56f,-.18f,.11f,.31f,.15f,.16f,.19f,.21f);
    market_body(side*.21f,1.02f,.12f,.085f,.10f,.31f,.64f,.45f,.33f);
   }
  }
  market_body(0,.48f,-.24f,.39f,.19f,.72f,.17f,.19f,.21f);
  market_panel(0,.41f,.42f,.12f,.38f,.13f,.14f,.17f,.18f);
  market_panel(0,.76f,.40f,.34f,.07f,.07f,.18f,.19f,.20f);
 }else if(runabout){
  market_body(0,.92f,-3.76f,.31f,.56f,.28f,.19f,.20f,.21f);
  market_body(0,.59f,1.83f,.82f,.15f,1.18f,.84f,.85f,.82f);
  for(int side=-1;side<=1;side+=2){
   market_panel(side*.45f,.57f,-.51f,.29f,.20f,.32f,.74f,.67f,.53f);
   market_panel(side*.45f,.65f,-.84f,.28f,.46f,.09f,.88f,.84f,.74f);
   market_panel(side*.89f,.54f,-.25f,.06f,.33f,1.33f,.76f,.78f,.77f);
  }
  glPushMatrix();glTranslatef(0,.65f,.66f);glRotatef(-20,1,0,0);
  market_panel(0,0,0,.92f,.48f,.043f,.25f,.40f,.46f);glPopMatrix();
  if(paint<0){
   market_body(.45f,.98f,-.43f,.19f,.30f,.17f,.19f,.38f,.48f);
   market_body(.45f,1.41f,-.42f,.12f,.16f,.12f,.58f,.40f,.28f);
  }
 }else if(sail){
  market_body(0,.78f,-.25f,1.03f,.47f,1.68f,.83f,.84f,.78f);
  market_panel(0,.8f,.35f,.055f,9.f,.055f,.61f,.64f,.65f);
  market_panel(0,1.87f,-1.3f,.05f,.09f,1.7f,.55f,.56f,.59f);
  if(paint<0){ /* Sails set underway. Berth boats have a furled mainsail. */
   glBegin(GL_TRIANGLES);glColor3f(.93f,.90f,.81f);
   glVertex3f(0,9.5f,.31f);glVertex3f(1.65f,1.99f,-2.6f);glVertex3f(0,1.99f,.31f);
   glColor3f(.86f,.85f,.76f);glVertex3f(0,8.8f,.47f);glVertex3f(0,1.28f,4.15f);glVertex3f(.97f,2.f,.70f);glEnd();
  }else market_body(0,2.f,-1.3f,.16f,.16f,1.7f,.77f,.74f,.67f);
 }else{
  market_body(0,1.07f,-.45f,1.74f,.87f,3.55f,.86f,.89f,.88f);
  market_body(0,1.79f,-.15f,1.42f,.63f,2.31f,.17f,.28f,.32f);
  market_body(0,2.26f,-.29f,1.49f,.22f,2.37f,.90f,.91f,.87f);
  market_panel(0,2.46f,-.52f,.05f,1.27f,.05f,.61f,.63f,.64f);
 }
}

static void leisure_ride(int kind,float steer,float travel){
 int bike=kind==40||kind==43,cart=kind==42,buggy=kind==41;
 float axle=cart?.82f:buggy?1.05f:bike?.70f:.62f;
 float half=bike?.18f:buggy?.82f:cart?.58f:.51f;
 float radius=cart?.24f:kind==43?.23f:.34f;
 for(int end=-1;end<=1;end+=2)for(int side=-1;side<=1;side+=2){
  if(bike&&side==1)continue;
  glPushMatrix();if(bike && end>0)steer_about(steer,.48f);
  float x=bike?0:side*half;
  rolling_wheel(x,radius,end*axle,bike?.12f:.19f,travel);glPopMatrix();
 }
 market_body(0,.45f,0,half,.22f,axle*1.30f,.22f,.23f,.24f);
 market_body(0,bike?.67f:.59f,axle*.60f,half,.19f,axle*.73f,buggy?.89f:.16f,cart?.63f:.42f,.18f);
 market_panel(0,bike?.76f:.62f,-.19f,half*.80f,.12f,.34f,.15f,.16f,.15f);
 if(cart||buggy){
  market_panel(0,.72f,-.54f,half*.80f,.41f,.095f,.43f,.35f,.23f);
  for(int side=-1;side<=1;side+=2)for(int end=-1;end<=1;end+=2)
   market_panel(side*half*.83f,.55f,end*axle*.74f,.034f,cart?1.18f:1.f,.034f,.22f,.23f,.21f);
  market_panel(0,cart?1.73f:1.55f,0,half,cart?.07f:.05f,axle*.86f,cart?.86f:.32f,cart?.83f:.33f,cart?.65f:.31f);
 }else{
  if(bike)steer_about(steer,.48f);
  market_panel(0,.65f,.48f,.055f,.45f,.065f,.51f,.52f,.49f);
  market_panel(0,1.08f,.48f,.32f,.045f,.05f,.16f,.16f,.16f);
  if(kind==43)market_body(0,.67f,.52f,.23f,.35f,.12f,.30f,.64f,.69f);
 }

}

/* ISO 40-foot standard-height container. Keep the load-bearing end frame
 * and paired doors for the silhouette; close views resolve the lock gear. */
static void freight_container(struct gpu_scene *s,float sill,const float *c,int detail){
 if(s->fleet_program)glUniform1i(s->fleet_finish,detail?-3:-2);
 market_panel(0,sill,0,1.219f,2.591f,6.096f,c[0],c[1],c[2]);
 if(s->fleet_program)glUniform1i(s->fleet_finish,-2);
 if(!detail)return;
 for(int side=-1;side<=1;side+=2){
  market_panel(side*1.20f,sill,0,.034f,.10f,6.10f,c[0]*.72f,c[1]*.72f,c[2]*.72f);
  market_panel(side*1.20f,sill+2.50f,0,.034f,.09f,6.10f,c[0],c[1],c[2]);
  for(int end=-1;end<=1;end+=2)
   market_panel(side*1.17f,sill,end*6.07f,.058f,2.59f,.055f,c[0]*.75f,c[1]*.75f,c[2]*.75f);
  for(int lock=0;lock<2;lock++){
   float x=side*(.27f+.57f*lock);
   market_panel(x,sill+.13f,6.12f,.022f,2.32f,.023f,.52f,.52f,.45f);
   market_panel(x+side*.10f,sill+.77f,6.15f,.11f,.033f,.022f,.40f,.39f,.32f);
  }
 }
 market_panel(0,sill+.07f,6.10f,.014f,2.45f,.013f,.12f,.13f,.12f);
}

/* Loft rectangular sections along the hood. Angled glass and the flared
 * radiator housing change the silhouette even after small fittings fade. */
static void freight_section(float base,float top,float width,float roof,float rear,float front,float top_rear,float top_front,const float *paint){
 glColor3fv(paint);
 glBegin(GL_QUAD_STRIP);
 for(int k=0;k<=4;k++){
  float side=(k%4==0 || k%4==3)?-1.f:1.f;
  int aft=k%4<2;
  glVertex3f(side*width,base,aft?rear:front);
  glVertex3f(side*roof,top,aft?top_rear:top_front);
 }
 glEnd();
 glBegin(GL_QUADS);
 glVertex3f(-roof,top,top_rear);glVertex3f(roof,top,top_rear);
 glVertex3f(roof,top,top_front);glVertex3f(-roof,top,top_front);glEnd();
}

/* Chamfered front corners of a North American wide-nose road locomotive. */
static void freight_nose(void){
 static const float plan[][2]={{-1.23f,5.78f},{-1.23f,7.18f},{-.82f,7.85f},
                               {.82f,7.85f},{1.23f,7.18f},{1.23f,5.78f}};
 glBegin(GL_QUAD_STRIP);glColor3f(.77f,.32f,.075f);
 for(int k=0;k<=6;k++){const float *v=plan[k%6];
  glVertex3f(v[0],1.18f,v[1]);glVertex3f(v[0],2.65f,v[1]);}
 glEnd();glBegin(GL_POLYGON);glColor3f(.64f,.28f,.08f);
 for(int k=0;k<6;k++)glVertex3f(plan[k][0],2.65f,plan[k][1]);
 glEnd();
}

/* Distant cars share one five-sided panel. Stream just its affine
 * transform and tint. Near vehicles still use the articulated meshes. */
struct traffic_batch {
 float origin[3],axes[3][3];
 unsigned count;
 float panels[96*8][4][4]; /* up to eight panels per market actor */
};

uint64_t pocket_scene_traffic_batches(void *ptr){return ((struct gpu_scene *)ptr)->traffic_batches;}
uint64_t pocket_scene_traffic_panels(void *ptr){return ((struct gpu_scene *)ptr)->traffic_panels;}

static int traffic_program_ready(struct gpu_scene *s){
 if(s->traffic_program)return 1;
 if(s->traffic_fallback)return 0;
 s->traffic_fallback=1;
 if(!scene_instancing(s))return 0;
 const char *vs="#version 120\n attribute vec4 colX,colY,colZ,offset;varying vec3 tint;"
  "void main(){vec3 p=mat3(colX.xyz,colY.xyz,colZ.xyz)*gl_Vertex.xyz+offset.xyz;"
  "gl_Position=gl_ModelViewProjectionMatrix*vec4(p,1.);tint=vec3(colX.w,colY.w,colZ.w)*gl_Vertex.w;}";
 const char *fs="#version 120\n varying vec3 tint;void main(){gl_FragColor=vec4(tint,1.);}";
 GLuint v=wildlife_shader(GL_VERTEX_SHADER,vs);if(!v)return 0;
 GLuint f=wildlife_shader(GL_FRAGMENT_SHADER,fs);if(!f){glDeleteShader(v);return 0;}
 GLuint program=glCreateProgram();glAttachShader(program,v);glAttachShader(program,f);
 glBindAttribLocation(program,4,"colX");glBindAttribLocation(program,5,"colY");
 glBindAttribLocation(program,6,"colZ");glBindAttribLocation(program,7,"offset");
 glLinkProgram(program);glDeleteShader(v);glDeleteShader(f);
 GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);
 if(!ok){glDeleteProgram(program);return 0;}
 static const float box[][4]={
  {-1,0,-1,.84f},{-1,1,-1,.84f},{-1,1,1,.84f},{-1,0,1,.84f},
  {-1,0,-1,.94f},{1,0,-1,.94f},{1,1,-1,.94f},{-1,1,-1,.94f},
  {1,0,-1,.84f},{1,1,-1,.84f},{1,1,1,.84f},{1,0,1,.84f},
  {-1,0,1,.94f},{1,0,1,.94f},{1,1,1,.94f},{-1,1,1,.94f},
  {-1,1,-1,1},{1,1,-1,1},{1,1,1,1},{-1,1,1,1}
 };
 GLint saved;glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&saved);
 glGenBuffers(2,s->traffic_buffers);
 glBindBuffer(GL_ARRAY_BUFFER,s->traffic_buffers[0]);
 glBufferData(GL_ARRAY_BUFFER,sizeof box,box,GL_STATIC_DRAW);
 GLint box_bytes=0,bytes=0;
 glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&box_bytes);
 glBindBuffer(GL_ARRAY_BUFFER,s->traffic_buffers[1]);
 glBufferData(GL_ARRAY_BUFFER,sizeof(((struct traffic_batch *)0)->panels),NULL,GL_STREAM_DRAW);
 glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&bytes);
 glBindBuffer(GL_ARRAY_BUFFER,saved);
 if(box_bytes!=(GLint)sizeof box || bytes!=(GLint)sizeof(((struct traffic_batch *)0)->panels)){
  glDeleteBuffers(2,s->traffic_buffers);memset(s->traffic_buffers,0,sizeof s->traffic_buffers);
  glDeleteProgram(program);return 0;
 }
 s->traffic_program=program;s->traffic_fallback=0;
 return 1;
}

static void traffic_frame(struct traffic_batch *batch,const float *p,float x,float y,float z){
 /* Same yaw, grade and crossfall as the fixed-function vehicle transform. */
 float yaw=p[4]*.017453293f,s=sinf(yaw),c=cosf(yaw);
 float grade=(int)p[0]==12?p[7]:p[7]*s+p[8]*c;
 float pitch=-atanf(fminf(.85f,fmaxf(-.85f,grade)));
 float roll=(int)p[0]==12?0.f:atanf(p[7]*c-p[8]*s);
 float a=cosf(pitch),b=sinf(pitch),u=cosf(roll),v=sinf(roll);
 float axes[3][3]={{c*u+s*b*v,a*v,-s*u+c*b*v},{-c*v+s*b*u,a*u,s*v+c*b*u},{s*a,-b,c*a}};
 memcpy(batch->axes,axes,sizeof axes);
 batch->origin[0]=p[1]-x;batch->origin[1]=p[2]-y;batch->origin[2]=p[3]-z;
}

static void traffic_panel(struct traffic_batch *batch,float x,float y,float z,float w,float h,float d,float r,float g,float b){
 if(!batch){panel_faces(x,y,z,w,h,d,r,g,b);return;}
 float (*out)[4]=batch->panels[batch->count++];
 for(int k=0;k<3;k++){
  float a=batch->axes[0][k],m=batch->axes[1][k],n=batch->axes[2][k];
  out[0][k]=w*a;out[1][k]=h*m;out[2][k]=d*n;
  out[3][k]=batch->origin[k]+x*a+y*m+z*n;
 }
 out[0][3]=r;out[1][3]=g;out[2][3]=b;out[3][3]=1;
}

static void draw_traffic_batch(struct gpu_scene *s,const struct traffic_batch *batch){
 if(!batch->count)return;
 glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);
 glUseProgram(s->traffic_program);
 glDisableClientState(GL_COLOR_ARRAY);glDisableClientState(GL_TEXTURE_COORD_ARRAY);
 glBindBuffer(GL_ARRAY_BUFFER,s->traffic_buffers[0]);
 glEnableClientState(GL_VERTEX_ARRAY);glVertexPointer(4,GL_FLOAT,0,0);
 glBindBuffer(GL_ARRAY_BUFFER,s->traffic_buffers[1]);
 glBufferSubData(GL_ARRAY_BUFFER,0,batch->count*sizeof batch->panels[0],batch->panels);
 for(int k=0;k<4;k++){
  glVertexAttribPointer(4+k,4,GL_FLOAT,GL_FALSE,sizeof batch->panels[0],(const void *)(k*4*sizeof(float)));
  glEnableVertexAttribArray(4+k);s->attribute_divisor(4+k,1);
 }
 s->draw_instances(GL_QUADS,0,20,batch->count);
 s->traffic_batches++;s->traffic_panels+=batch->count;
 for(int k=4;k<8;k++){s->attribute_divisor(k,0);glDisableVertexAttribArray(k);}
 glUseProgram(0);glPopClientAttrib();
}

/* At small projected sizes retain the roofline, chassis and lamps
 * without submitting the individual wheel and trim meshes. */
static void distant_car(struct traffic_batch *batch,int kind,unsigned paint,int lamps,float day){
 const float *color=fleet_paint[paint%32%10];
 float light=.26f+.74f*day;
 float r=color[0]*light,g=color[1]*light,b=color[2]*light;
 int tall=kind==15 || kind==17 || kind==24 || kind==25;
 float roof=kind==10?1.2f:tall?1.85f:1.53f;
 float length=tall?2.55f:2.22f;
 float belt=roof*.62f;
 if(!batch)glBegin(GL_QUADS);
 traffic_panel(batch,0,.04f,0,.90f,.27f,length*.82f,.042f,.045f,.05f);
 traffic_panel(batch,0,.27f,0,.95f,belt-.27f,length,r,g,b);
 traffic_panel(batch,0,belt,-.21f,.82f,roof-belt-.08f,tall?1.68f:1.30f,.11f*light,.18f*light,.23f*light);
 traffic_panel(batch,0,roof-.08f,-.21f,.8f,.08f,tall?1.59f:1.18f,r,g,b);
 for(int side=-1;side<=1;side+=2){
  int flash=lamps&(side<0?4:8);
  float red=flash||(lamps&1)?1.f:(lamps&2)?.8f:.48f;
  /* Give a lit lens a visible top edge in an oblique aerial view.
   * Keep the same panel count in both rendering paths. */
  float lens=(lamps&2) && day<.6f?.16f:.035f;
  float front=flash||(lamps&2)?1.f:.55f;
  traffic_panel(batch,side*.67f,belt-.21f,-length,.21f,.15f,lens,red,flash?.55f:.03f,.02f);
  traffic_panel(batch,side*.67f,belt-.21f,length,.21f,.15f,lens,front,flash?.55f:front*.94f,flash?.02f:front*.80f);
 }
 if(!batch)glEnd();
}

/* Vans and heavy vehicles can be only a few pixels wide, especially in
 * a mirror. Keep their full-length silhouettes, glazing and lamp positions. */
static void distant_commercial(struct traffic_batch *batch,int kind,unsigned paint,int lamps,float day){
 int van=kind==5,bus=kind==11;
 const float *color=fleet_paint[paint%32%10];
 float light=.26f+.74f*day;
 float width=van?1.f:1.24f,tail=van?2.8f:bus?5.8f:7.8f,nose=kind==12?7.45f:tail;
 if(!batch)glBegin(GL_QUADS);
 traffic_panel(batch,0,.04f,0,width*.88f,.42f,tail*.86f,.042f,.045f,.05f);
 if(kind==12){
  traffic_panel(batch,0,.46f,5.7f,width,2.9f,1.75f,color[0]*light,color[1]*light,color[2]*light);
  traffic_panel(batch,0,.94f,-2.12f,1.28f,3.13f,5.68f,.74f*light,.75f*light,.72f*light);
 }else{
  traffic_panel(batch,0,.38f,0,width,van?2.12f:2.68f,tail,color[0]*light,color[1]*light,color[2]*light);
  if(bus)traffic_panel(batch,0,1.62f,0,width+.02f,1.12f,5.45f,.15f*light,.24f*light,.27f*light);
 }
 traffic_panel(batch,0,van?1.25f:1.59f,nose+.01f,width*.88f,van?.94f:1.2f,.025f,.13f*light,.20f*light,.23f*light);
 for(int side=-1;side<=1;side+=2){
  int flash=lamps&(side<0?4:8);
  /* Give a lit lens a visible top edge in an oblique aerial view.
   * Keep the same panel count in both rendering paths. */
  float lens=(lamps&2) && day<.6f?.16f:.035f;
  float front=flash||(lamps&2)?1.f:.55f;
  traffic_panel(batch,side*width*.77f,.79f,nose+.04f,.19f,.14f,lens,front,flash?.55f:front*.94f,flash?.02f:front*.80f);
  traffic_panel(batch,side*width*.77f,.98f,-tail-.03f,.17f,.14f,lens,flash||(lamps&1)?1.f:.6f,flash?.55f:.035f,.025f);
 }
 if(!batch)glEnd();
}

/* Open-faced hood in scalp coordinates. Use the same animated crown vertex
 * as hats, leaving the eyes clear beneath the short brim. */
static void rain_shell(const float *head,const float *dye,int poncho,float pose,float day){
 static const float hood[][4]={
  /* height, width, depth, half-angle of face opening */
  {.044f,0,0,0},{.022f,.082f,.113f,0},{-.035f,.113f,.170f,0},
  {-.109f,.124f,.162f,.81f},{-.219f,.122f,.175f,.69f},
  {-.256f,.133f,.176f,0},{-.310f,.165f,.183f,0}
 };
 glPushMatrix();glTranslatef(head[0],head[1],head[2]-.026f);
 glBegin(GL_QUADS);
 float last[7][3];
 for(int i=0;i<=16;i++){
  float a=i*.125f-1.f,shade=.63f-.12f*sinf(a*3.141593f);
  float ring[7][3];
  for(int j=0;j<7;j++){
   const float *row=hood[j];
   float t=3.141593f+a*(3.141593f-row[3]);
   ring[j][0]=row[1]*sinf(t);
   ring[j][1]=row[0];
   ring[j][2]=row[2]*cosf(t);
   if(i && j){
    float light=(shade+(j<=2?.23f:j==6?-.14f:0.f))*(.35f+.65f*day);
    glColor3f(dye[0]*light,dye[1]*light,dye[2]*light);
    glVertex3fv(last[j-1]);glVertex3fv(last[j]);glVertex3fv(ring[j]);glVertex3fv(ring[j-1]);
   }
  }
  memcpy(last,ring,sizeof ring);
 }
 glEnd();
 glPopMatrix();
 if(!poncho)return;
 /* Widen from shoulders to a fluted hem with a contrasting taped edge.
  * The lower edge trails the stride instead of turning with the head. */
 static const float cape[][3]={{.23f,.10f,.11f},{.35f,.30f,.21f},
                               {.79f,.40f,.28f},{.816f,.405f,.283f},{.87f,.41f,.29f}};
 float swing=pose<12.f?.034f*sinf(pose*.523599f):0.f;
 glBegin(GL_QUADS);
 for(int i=0;i<=24;i++){
  float t=i*.2617994f,u=sinf(t),v=cosf(t),fold=cosf(8*t);
  float ring[5][3];
  for(int j=0;j<5;j++){
   float drape=j>1?1.f:0.f;
   ring[j][0]=head[0]*(1.f-.75f*drape)+u*(cape[j][1]+.012f*fold*drape);
   ring[j][1]=head[1]-cape[j][0]+drape*(.075f*u*u+u*swing);
   ring[j][2]=head[2]+v*(cape[j][2]+.018f*fold*drape);
   if(i && j){
    float light=(.64f+.14f*u+.09f*fold+(j==1?.20f:0.f))*(.35f+.65f*day);
    if(j==3)glColor3f(.79f*light,.82f*light,.78f*light);
    else glColor3f(dye[0]*light,dye[1]*light,dye[2]*light);
    glVertex3fv(last[j-1]);glVertex3fv(last[j]);glVertex3fv(ring[j]);glVertex3fv(ring[j-1]);
   }
  }
  memcpy(last,ring,sizeof ring);
 }
 glEnd();
}

/* A shallow eight-rib canopy. The shaft follows the baked left-hand grip,
 * while the canopy stays above the head through the walk cycle. */
static void rain_umbrella(unsigned seed,float anchors[2][3],float day){
 static const float cloth[][3]={{.69f,.09f,.08f},{.15f,.33f,.58f},{.14f,.16f,.20f},
                                {.85f,.58f,.12f},{.15f,.39f,.32f},{.42f,.19f,.39f}};
 static const float rim[][2]={{1,0},{.707f,.707f},{0,1},{-.707f,.707f},
                              {-1,0},{-.707f,-.707f},{0,-1},{.707f,-.707f},{1,0}};
 const float *dye=cloth[market_choice(seed,23,6)],*grip=anchors[0];
 float x=grip[0]*.62f,z=grip[2]*.25f,top=anchors[1][1]+.56f;
 glColor3f(.23f,.24f,.26f);
 glBegin(GL_LINES);glVertex3fv(grip);glVertex3f(x,top+.045f,z);glEnd();
 glBegin(GL_TRIANGLES);
 for(int j=0;j<8;j++){
  float light=(.34f+.66f*day)*(.87f+.13f*rim[j][0]);
  float a=rim[j][0],b=rim[j][1],c=rim[j+1][0],d=rim[j+1][1];
  glColor3f(dye[0]*light,dye[1]*light,dye[2]*light);
  glVertex3f(x,top,z);glVertex3f(x+.34f*a,top-.08f,z+.34f*b);glVertex3f(x+.34f*c,top-.08f,z+.34f*d);
  glColor3f(.76f*dye[0]*light,.76f*dye[1]*light,.76f*dye[2]*light);
  glVertex3f(x+.34f*a,top-.08f,z+.34f*b);glVertex3f(x+.58f*a,top-.27f,z+.58f*b);glVertex3f(x+.58f*c,top-.27f,z+.58f*d);
  glVertex3f(x+.34f*a,top-.08f,z+.34f*b);glVertex3f(x+.34f*c,top-.08f,z+.34f*d);glVertex3f(x+.58f*c,top-.27f,z+.58f*d);
 }
 glEnd();
}

static void walker_hair(struct gpu_scene *s,unsigned seed,float pose,const float *motion,float anchors[2][3]){
 unsigned hair=market_choice(seed,8,MARKET_HEAD_LOOKS);
 if(hair && s->people[seed&1].program){
  static const unsigned cap_dyes[]={0,1,5,6,8,9,15,16};
  const float *locks=market_hair_swatch(seed);
  float face=((int)((seed>>2)&15u)-7)*.009f;
  glPushMatrix();glScalef(1.f+face,1,1);
  if(motion){
   glRotatef(motion[3]*57.29578f,0,1,0);
   glTranslatef(0,1.44f,0);glRotatef(motion[6]*57.29578f,1,0,0);glTranslatef(0,-1.44f,0);
  }
  glTranslatef(anchors[1][0],anchors[1][1],anchors[1][2]);
  market_headwear(hair,hair==1?market_dyes[cap_dyes[market_choice(seed,12,8)]]:locks);
  if(hair==3||hair>=6)
   market_tied_hair(hair,locks,pose<12.f?sinf(pose*.5235988f):0.f);
  glPopMatrix();
 }
}

/* Local origin is the rim centre. Only the portable board needs a stand. */
static void practice_hoop(float flex,float height,float day){
 float light=height>0.f?.32f+.68f*day:1.f;
 glPushAttrib(GL_ENABLE_BIT|GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT|GL_CURRENT_BIT);
 glDisable(GL_CULL_FACE);
 if(height>0.f){
  glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);
  glBegin(GL_TRIANGLE_FAN);
  glColor4f(.04f,.05f,.07f,.74f);glVertex3f(0,-height+.02f,.81f);
  glColor4f(.04f,.05f,.07f,0.f);
  for(int i=0;i<=24;i++)glVertex3f(.74f*cosf(i*.2617994f),-height+.02f,.81f+.83f*sinf(i*.2617994f));
  glEnd();glDepthMask(GL_TRUE);glDisable(GL_BLEND);
  market_panel(0,-height-.045f,.81f,.40f,.205f,.48f,.105f*light,.145f*light,.17f*light);
  market_panel(0,-height+.16f,.81f,.32f,.055f,.40f,.19f*light,.23f*light,.26f*light);
  glColor3f(.19f*light,.24f*light,.27f*light);bike_tube(0,-height+.13f,.56f,.36f,.56f,.063f);
  glColor3f(.08f*light,.15f*light,.18f*light);bike_tube(0,-height+.19f,.56f,-.93f,.56f,.083f);
  for(int side=-1;side<=1;side+=2){
   glColor3f(.28f*light,.32f*light,.34f*light);
   bike_tube(.045f*side,-height+.21f,1.19f,-height+.88f,.56f,.022f);
   bike_tube(.034f*side,-.18f,.56f,.28f,.36f,.027f);
   bike_tube(.034f*side,.33f,.56f,.33f,.36f,.027f);
  }
 }
 market_panel(0,-.105f,.34f,.59f,.68f,.035f,.06f*light,.19f*light,.24f*light);
 market_panel(0,-.067f,.30f,.55f,.60f,.01f,.89f*light,.88f*light,.78f*light);
 for(int side=-1;side<=1;side+=2){
  market_panel(.235f*side,.02f,.28f,.015f,.33f,.012f,.88f*light,.24f*light,.09f*light);
  market_panel(0,.17f+side*.15f,.28f,.23f,.03f,.012f,.88f*light,.24f*light,.09f*light);
 }
 market_panel(0,-.04f,.24f,.09f,.06f,.055f,.88f*light,.24f*light,.09f*light);
 /* Round steel rim and linked diamonds. The net stretches on a make. */
 for(int j=0;j<8;j++){
  float b=j*.7853982f,c=b+.7853982f;
  float r=.21f+.016f*cosf(b),t=.21f+.016f*cosf(c);
  glBegin(GL_QUAD_STRIP);
  for(int i=0;i<=36;i++){
   float a=i*.17453293f,x=cosf(a),z=sinf(a);
   float shade=.72f+.19f*sinf(b)+.09f*cosf(b)*x;
   glColor3f(shade*light,.24f*shade*light,.045f*light);
   glVertex3f(r*x,.016f*sinf(b),r*z);glVertex3f(t*x,.016f*sinf(c),t*z);
  }
  glEnd();
 }
 glBegin(GL_QUADS);
 for(int j=0;j<5;j++)for(int i=0;i<12;i++){
  float a=(2*i+(j%2))*.2617994f;
  float h=.074f+.015f*flex,r=.21f-j*(.018f-.008f*flex),t=r-.018f+.008f*flex;
  for(int side=-1;side<=1;side+=2){
   float b=a+.2617994f*side;
   glColor3f((.80f+.13f*cosf(a))*light,(.78f+.12f*cosf(a))*light,(.71f+.12f*cosf(a))*light);
   glVertex3f(r*cosf(a)-.004f,-j*h,r*sinf(a));glVertex3f(r*cosf(a)+.004f,-j*h,r*sinf(a));
   glVertex3f(t*cosf(b)+.004f,-(j+1)*h,t*sinf(b));glVertex3f(t*cosf(b)-.004f,-(j+1)*h,t*sinf(b));
  }
 }
 glEnd();glPopAttrib();
}

/* Rotate the leather coordinates alone. Normals and lights stay in world
 * space, including when the player turns with the ball in hand. */
static GLuint practice_ball_program(void){
 const char *vs="#version 120\n"
  "varying vec3 local;void main(){local=gl_Vertex.xyz;gl_Position=ftransform();}";
 const char *fs="#version 120\n"
  "varying vec3 local;uniform vec4 rotation,sun,lamp;uniform vec3 eye;uniform float day;"
  "void main(){vec3 p=normalize(local),n=p;"
  "n.xz=mat2(rotation.x,-rotation.y,rotation.y,rotation.x)*n.xz;"
  "p.yz=mat2(rotation.z,-rotation.w,rotation.w,rotation.z)*p.yz;"
  "p.xz=mat2(.81915,.57358,-.57358,.81915)*p.xz;"
  // Two great circles and two curved channels around the end panels.
  "float edge=min(min(abs(p.x),abs(p.y)),abs(abs(p.z)-.40-.32*p.y*p.y));"
  "float aa=clamp(length(fwidth(p))*.33,.002,.09);"
  "float groove=1.-smoothstep(.021-aa,.021+aa,edge);"
  "vec3 cell=fract(floor(p*83.)*.1031);cell+=dot(cell,cell.yzx+33.33);"
  "float grain=(fract((cell.x+cell.y)*cell.z)-.5)*(1.-smoothstep(.005,.024,aa));"
  "vec3 hide=mix(vec3(.73,.272,.083)*(1.+.145*grain),vec3(.105,.065,.046),groove);"
  "hide*=.85+.15*smoothstep(.018,.054,edge);"
  "vec3 v=normalize(eye-local);"
  "vec3 sky=mix(vec3(.29,.24,.21),vec3(.66,.72,.82),.5+.5*n.y)*(.43+.57*day);"
  "vec3 color=hide*sky;"
  "for(int i=0;i<2;i++){vec4 src=i==0?sun:lamp;"
  "if(src.w>0.){vec3 l=normalize(src.xyz),h=normalize(l+v);"
  "float diffuse=max(0.,dot(n,l)),shine=pow(max(0.,dot(n,h)),22.);"
  "vec3 tint=i==0?vec3(1.,.95,.86):vec3(1.,.77,.53);"
  "color+=tint*src.w*(hide*diffuse+.16*shine*(1.+grain)*(1.-.75*groove));}}"
  "gl_FragColor=vec4(color,1.);}";
 GLuint vert=wildlife_shader(GL_VERTEX_SHADER,vs);
 if(!vert)return 0;
 GLuint frag=wildlife_shader(GL_FRAGMENT_SHADER,fs);
 if(!frag){glDeleteShader(vert);return 0;}
 GLuint program=glCreateProgram();glAttachShader(program,vert);glAttachShader(program,frag);
 glLinkProgram(program);glDeleteShader(vert);glDeleteShader(frag);
 GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);
 if(!ok){glDeleteProgram(program);return 0;}
 return program;
}

static void practice_ball(struct gpu_scene *s,const float *p,float ex,float ey,float ez,float day,float sun_angle,int weather){
 if(!s->ball_program && !s->ball_fallback){
  s->ball_program=practice_ball_program();
  s->ball_fallback=!s->ball_program;
 }
 GLuint program=s->ball_program;
 if(program){
  float yaw=p[4]*.017453293f,spin=p[5]*.017453293f+.38f;
  float lamp[4]={0};
  for(unsigned i=0;i<s->street_lamp_count;i++){
   const float *q=s->street_lamps[i];
   float x=q[0]-p[1],y=q[1]-p[2],z=q[2]-p[3],r2=x*x+z*z;
   float range=fabsf(q[3]);
   if(q[3]<0.f && range<.5f)continue; /* Siding uplight. */
   if(range>.5f && (y<0 || r2>3.24f*y*y))continue;
   float intensity=(1.f-day)/(1.f+(range>.5f?.015f:.35f)*(r2+y*y));
   if(range>.5f && range<.8f)intensity*=(range-.51f)/.24f;
   if(range==.125f)intensity*=.18f;
   if(intensity>lamp[3] && r2+y*y>.001f){
    lamp[0]=x;lamp[1]=y;lamp[2]=z;lamp[3]=intensity;
   }
  }
  glUseProgram(program);
  glUniform4f(glGetUniformLocation(program,"rotation"),cosf(yaw),sinf(yaw),cosf(spin),sinf(spin));
  glUniform3f(glGetUniformLocation(program,"eye"),ex-p[1],ey-p[2],ez-p[3]);
  glUniform1f(glGetUniformLocation(program,"day"),day);
  glUniform4f(glGetUniformLocation(program,"sun"),-cosf(sun_angle),.13f+.83f*day,-sinf(sun_angle),day*(weather?.30f:.65f));
  glUniform4fv(glGetUniformLocation(program,"lamp"),1,lamp);
 }
 glPushAttrib(GL_ENABLE_BIT|GL_CURRENT_BIT|GL_LIGHTING_BIT);
 glDisable(GL_CULL_FACE);glShadeModel(GL_SMOOTH);
 for(int i=0;i<20;i++){
  float a=i*.15707963f,b=(i+1)*.15707963f;
  float r=p[6]*sinf(a),h=p[6]*cosf(a),r2=p[6]*sinf(b),h2=p[6]*cosf(b);
  glBegin(GL_QUAD_STRIP);
  for(int j=0;j<=40;j++){
   float t=j*.15707963f,x=cosf(t),z=sinf(t);
   if(!program)glColor3f(.49f+1.9f*h,.19f+.85f*h,.07f);
   glVertex3f(r*x,h,r*z);
   if(!program)glColor3f(.49f+1.9f*h2,.19f+.85f*h2,.07f);
   glVertex3f(r2*x,h2,r2*z);
  }
  glEnd();
 }
 glPopAttrib();glUseProgram(0);
}

/* First-person carry pose. Use the same wardrobe and complexion choices
   as the walking model. Each product rests on an upturned palm. */
static void market_carry_hand(unsigned seed,float side){
 const float *coat=market_dyes[market_choice(seed,2,20)];
 float c=market_choice(seed,7,16)/15.f,a=fminf(1.f,2*c),b=fmaxf(0,2*c-1);
 float r=.98f-.26f*a-.40f*b,g=.81f-.33f*a-.29f*b,blue=.71f-.37f*a-.20f*b;
 glPushMatrix();glTranslatef(side*.185f,.855f,0);
 glColor3f(.60f*coat[0],.60f*coat[1],.60f*coat[2]);
 bike_tube(0,-.21f,-.45f,-.029f,-.092f,.052f);
 glColor3f(.42f*coat[0],.42f*coat[1],.42f*coat[2]);
 bike_tube(0,-.041f,-.115f,-.028f,-.089f,.055f);
 market_body(0,-.012f,-.048f,.052f,.034f,.076f,r*.86f,g*.86f,blue*.86f);
 for(int i=0;i<4;i++){
  float x=side*(i-1.5f)*.025f;
  market_body(x,.006f,.038f,.014f,.019f,.062f-.004f*abs(i-1),r,g,blue);
 }
 glRotatef(side*28.f,0,0,1);
 market_body(-side*.046f,.048f,-.056f,.021f,.061f,.024f,r,g,blue);
 glPopMatrix();
}

static void market_cart_load(const struct gpu_scene *s){
 if(!s->cart_count)return;
 glPushAttrib(GL_ENABLE_BIT|GL_TEXTURE_BIT|GL_CURRENT_BIT);
 glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);
 glActiveTexture(GL_TEXTURE0);glClientActiveTexture(GL_TEXTURE0);
 glBindBuffer(GL_ARRAY_BUFFER,s->cart_buffer);
 glDisable(GL_CULL_FACE);glDisable(GL_TEXTURE_2D);
 glEnableClientState(GL_VERTEX_ARRAY);glEnableClientState(GL_COLOR_ARRAY);
 glVertexPointer(3,GL_FLOAT,32,0);glColorPointer(3,GL_FLOAT,32,(void *)12);
 glDrawArrays(GL_QUADS,0,s->cart_solid);
 if(s->product_tags && s->cart_count>s->cart_solid){
  glEnable(GL_TEXTURE_2D);glBindTexture(GL_TEXTURE_2D,s->product_tags);
  glEnableClientState(GL_TEXTURE_COORD_ARRAY);glTexCoordPointer(2,GL_FLOAT,32,(void *)24);
  glDrawArrays(GL_QUADS,s->cart_solid,s->cart_count-s->cart_solid);
 }
 glPopClientAttrib();glPopAttrib();
}

/* The solid lenses and their soft, depth-tested halos share the aircraft's
 * local frame. The camera can orbit the helicopter independently of yaw. */
static void flight_lens(const GLfloat *view,float x,float y,float z,float r,float g,float b,float gain){
 if(gain<=0)return;
 for(int core=0;core<2;core++){
  float radius=core?.085f:.35f;
  glBegin(GL_TRIANGLE_FAN);
  glColor4f(r,g,b,gain*(core?1.f:.37f));glVertex3f(x,y,z);
  glColor4f(r,g,b,core?.45f*gain:0.f);
  for(int i=0;i<=12;i++){
   float u=radius*cosf(i*.5235988f),v=radius*sinf(i*.5235988f);
   glVertex3f(x+u*view[0]+v*view[1],y+u*view[4]+v*view[5],z+u*view[8]+v*view[9]);
  }
  glEnd();
 }
}

static void flight_lights(int rotor,int landing,float age,float day){
 GLfloat view[16];glGetFloatv(GL_MODELVIEW_MATRIX,view);
 glPushAttrib(GL_ENABLE_BIT|GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT|GL_LIGHTING_BIT|GL_CURRENT_BIT);
 glDisable(GL_LIGHTING);glDisable(GL_TEXTURE_2D);glDisable(GL_CULL_FACE);
 glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE);glDepthMask(GL_FALSE);glShadeModel(GL_SMOOTH);
 float phase=fmodf(age,1.2f),nav=1.f-.63f*day;
 float flash=phase<.07f || (phase>.16f && phase<.23f);
 for(int side=-1;side<=1;side+=2){
  float x=side*(rotor?1.f:6.29f),y=rotor?1.46f:2.90f,z=rotor?.1f:.37f;
  flight_lens(view,x,y,z,side<0?1.f:.025f,side<0?.035f:1.f,.095f,nav);
  flight_lens(view,x,y,z-.16f,.91f,.95f,1.f,flash);
  if(landing && !rotor)flight_lens(view,side*2.15f,2.9f,1.41f,1.f,.96f,.82f,1.f);
 }
 if(landing && rotor)flight_lens(view,0,.78f,1.73f,1.f,.96f,.82f,1.f);
 flight_lens(view,0,rotor?2.13f:2.15f,rotor?-5.09f:-4.64f,1.f,.94f,.84f,nav);
 flight_lens(view,0,rotor?2.54f:3.62f,rotor?-4.75f:-3.99f,1.f,.025f,.01f,
             fmaxf(0.f,1.f-fabsf(phase-.68f)*6.f));
 glPopAttrib();
}

/* Subpixel lenses need a soft screen-space footprint. Emit the visible
 * fleet together, after opaque bodies have written depth. */
static void traffic_glow(float x,float y,float z,const float *across,const float *along,
                         float width,float length,const float *rgb,float gain){
 static const float ring[][2]={{1,0},{.707f,.707f},{0,1},{-.707f,.707f},{-1,0},
                               {-.707f,-.707f},{0,-1},{.707f,-.707f},{1,0}};
 if(gain<.006f)return;
 for(int i=0;i<8;i++){
  glColor4f(rgb[0],rgb[1],rgb[2],gain);glVertex3f(x,y,z);
  glColor4f(rgb[0],rgb[1],rgb[2],0);
  for(int j=i;j<=i+1;j++){
   float a=width*ring[j][0],b=length*ring[j][1];
   glVertex3f(x+a*across[0]+b*along[0],y+a*across[1]+b*along[1],z+a*across[2]+b*along[2]);
  }
 }
}

static unsigned vehicle_slot(int kind){
 return kind==61?14:(kind>=22 && kind<=25)?10+(unsigned)(kind-22):kind==5?1:kind==11?2:kind==12?3:kind==14?4:(kind==17 || kind==62)?7:kind==18?8:kind==19?9:kind==15?5:0;
}

static void traffic_lights(const struct gpu_scene *scene,const float **cars,int count,float ex,float ey,float ez,float focal,float day,float haze){
 if(!count || focal<=0)return;
 static const float white[]={1,.96f,.83f},red[]={1,.035f,.012f};
 GLfloat view[16];glGetFloatv(GL_MODELVIEW_MATRIX,view);
 float right[]={view[0],view[4],view[8]},up[]={view[1],view[5],view[9]};
 glPushAttrib(GL_ENABLE_BIT|GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT|GL_LIGHTING_BIT|GL_CURRENT_BIT);
 glDisable(GL_LIGHTING);glDisable(GL_TEXTURE_2D);glDisable(GL_CULL_FACE);glDisable(GL_FOG);
 glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE);glDepthMask(GL_FALSE);glShadeModel(GL_SMOOTH);
 glBegin(GL_TRIANGLES);
 for(int i=0;i<count;i++){
  const float *p=cars[i];
  float x=p[1]-ex,y=p[2]-ey,z=p[3]-ez,range=sqrtf(x*x+y*y+z*z);
  if(range<1.f)continue;
  float gain=fminf(1.f,(.66f-day)*3.f)*expf(-haze*range);
  float pixel=range/focal,heading=p[4]*.017453293f,s=sinf(heading),c=cosf(heading);
  int kind=(int)p[0],tall=kind==15 || kind==17 || kind==24 || kind==25;
  float length=kind==12?7.8f:kind==11?5.8f:kind==5?2.8f:tall?2.55f:2.22f;
  float grade=kind==12?p[7]:p[7]*s+p[8]*c;
  float across[]={c,0,-s},along[]={s,grade,c};
  for(int end=-1;end<=1;end+=2){
   const float *rgb=end>0?white:red;
   float tip=end*(kind==12 && end>0?7.45f:length),at=tip+end*.18f;
   const float *lens=scene->lens[vehicle_slot(kind)][end>0];
   int fitted=range<45.f && lens[2]>.01f && !(kind==5 && (int)p[5]>>14);
   if(fitted)at=(lens[2]+.032f)*end;
   float brake=end<0 && ((int)p[5]&1)?1.5f:1.f;
   float facing=-end*(x*s+z*c)/range;
   float power=gain*brake*fmaxf(.08f,.55f+.62f*facing);
   /* Spill stays in road space, including when viewed from behind. */
   float pool=tip+(end>0?6.f:-1.5f);
   traffic_glow(x+s*pool,y+.18f+grade*pool,z+c*pool,across,along,end>0?3.2f:2.f,end>0?10.f:3.f,
                rgb,gain*brake*(end>0?.42f:.19f));
   /* Let the two lenses converge smoothly into one unresolved light. */
   float split=fminf(1.f,.7f/pixel),radius=fmaxf(.32f,pixel*1.9f);
   float height=fitted?lens[1]:kind==5?.94f:.76f;
   float track=fitted?lens[0]:kind==5?.87f:.69f;
   for(int side=-1;side<=1;side+=2){
    float offset=side*track*split;
    float u=x+s*at+c*offset,v=y+height+grade*at,w=z+c*at-s*offset;
    int flash=(int)p[5]&(side<0?4:8);
    static const float amber[]={1.f,.43f,.014f};
    if(fitted){
     float width=fmaxf(.105f,lens[3]+.042f);
     float intensity=power*(flash?1.f:end>0?.84f:brake>1.f?.76f:.4f);
     traffic_glow(u,v,w,across,up,width,.085f,flash?amber:rgb,intensity);
     traffic_glow(u,v,w,right,up,width*1.85f,.29f,flash?amber:rgb,intensity*.32f);
    }else{
     traffic_glow(u,v,w,right,up,radius,radius,flash?amber:rgb,power*(.54f+.46f*split));
     traffic_glow(u,v,w,right,up,radius*2.6f,radius*2.6f,rgb,power*.17f);
    }
   }
  }
 }
 glEnd();glPopAttrib();
}

/* A serviceable container garden. Growth is 0 for bare cedar, 100 when ripe. */
static void market_trellis(int growth,float age){
 for(int s=-1;s<=1;s+=2)
  market_panel(s*.318f,-.06f,-.16f,.021f,1.25f,.021f,.49f,.27f,.12f);
 for(int j=0;j<6;j++){
  market_panel(0,.18f+.192f*j,-.14f,.365f,.032f,.013f,.74f,.46f,.23f);
  if(j<4)market_panel(-.207f+.138f*j,.18f,-.168f,.012f,.99f,.014f,.61f,.38f,.17f);
 }
 if(!growth)return;
 float t=growth*.01f;
 for(int s=-1;s<=1;s+=2){
  glPushMatrix();glTranslatef(.16f*s,0,.035f);
  glRotatef(2.f*s+sinf(age*1.5f+s),0,0,1);
  float height=.32f+.76f*t;
  market_panel(0,0,0,.012f,height,.012f,.15f,.36f,.12f);
  for(int i=0;i<4+(int)(6*t);i++){
   float y=.15f+.10f*i;
   glPushMatrix();glTranslatef(0,y,0);glRotatef(i*141.f,0,1,0);
   glRotatef(14.f+7.f*sinf(i+age),0,0,1);
   market_body(.092f,0,0,.123f,.019f,.049f,.14f,.34f+.02f*i,.064f);
   glPopMatrix();
  }
  for(int i=0;i<3;i++){
   if(growth<35+12*i)continue;
   float size=.026f+.034f*t,y=.29f+i*.207f;
   float red=growth==100?1.f:fmaxf(0.f,(t-.72f)*2.4f);
   for(int k=-1;k<=1;k+=2){
    float x=k*.061f;
    market_body(x,y+x*.38f,.082f,size,size*.9f,size,.36f+.58f*red,.58f-.49f*red,.045f);
    market_body(x,y+x*.38f+size*.82f,.082f,.034f,.01f,.029f,.18f,.34f,.06f);
   }
  }
  glPopMatrix();
 }
}

static void market_garden(int model,int state,float age){
 if(model==20){market_trellis(state,age);return;}
 if(model==21){
  market_panel(0,-.06f,0,.028f,.49f,.028f,.12f,.15f,.16f);
  market_panel(0,.405f,0,.082f,.025f,.082f,.15f,.17f,.20f);
  market_panel(0,.43f,0,.062f,.118f,.062f,state?1.f:.71f,state?.85f:.74f,state?.51f:.70f);
  for(int i=-1;i<=1;i+=2)for(int j=-1;j<=1;j+=2)
   market_panel(.067f*i,.43f,.067f*j,.007f,.12f,.007f,.12f,.14f,.15f);
  market_panel(0,.55f,0,.102f,.028f,.102f,.11f,.14f,.15f);
  for(int i=-1;i<=1;i++)market_panel(i*.054f,.578f,0,.025f,.005f,.079f,.13f,.23f,.36f);
 }else if(model==22){
  for(int i=0;i<6;i++)market_panel(0,.03f+i%3*.05f,(i/3-.5f)*.11f,.56f,.043f,.049f,.69f,.41f+.02f*i,.19f);
  market_panel(-.19f,.18f,0,.02f,.046f,.18f,.92f,.63f,.14f);
  market_panel(-.19f,.18f,.15f,.085f,.062f,.027f,.20f,.22f,.22f);
 }else if(model==26){
  /* Brass mister clipped to the lattice with a riser down to the soil. */
  market_panel(.315f,-.01f,-.09f,.012f,.63f,.012f,.15f,.20f,.16f);
  market_panel(.07f,.586f,-.09f,.26f,.021f,.017f,.60f,.43f,.21f);
  for(int j=-1;j<=1;j++){
   market_body(.18f*j,.575f,-.09f,.031f,.029f,.032f,.77f,.56f,.22f);
   for(int i=0;i<10;i++){
    float t=fmodf(age*2.4f+i*.19f+.13f*j,1.f);
    market_body(.18f*j+.08f*t*sinf(i),.55f*(1-t*t),-.09f+.26f*t,.007f,.023f,.008f,.54f,.81f,1.f);
   }
  }
 }else{
  market_panel(0,.015f,0,.30f,.025f,.21f,.41f,.22f,.12f);
  for(int s=-1;s<=1;s+=2)for(int i=0;i<3;i++){
   market_panel(0,.035f+i*.058f,s*.21f,.30f,.048f,.012f,.75f,.48f,.26f);
   market_panel(s*.29f,.035f+i*.058f,0,.012f,.048f,.21f,.65f,.37f,.15f);
  }
  if(model==25)market_panel(0,.2f,0,.28f,.08f,.193f,.10f,.23f,.39f);
  if(model==23 && !state)for(int i=-1;i<=1;i++){
   market_panel(i*.18f,.04f,0,.075f,.18f,.08f,.59f,.26f,.14f);
   for(int s=-1;s<=1;s+=2)market_body(i*.18f+s*.035f,.255f,0,.044f,.078f,.067f,.19f,.51f,.14f);
  }
  if(model==24 && state==2)for(int i=-2;i<=2;i++)for(int j=-1;j<=1;j++)
   market_body(i*.107f,.18f+.03f*cosf(i+j),j*.112f,.054f,.052f,.054f,.88f,.12f,.06f);
 }
}

static float leaf_random(unsigned *seed){
 *seed=*seed*1664525u+1013904223u;
 return (float)(*seed>>8)*(1.f/16777216.f);
}

/* A strip of windblown debris, anchored to the street rather than the camera.
   Curled leaf halves share a raised vein. One batch per visible strip. */
static void gutter_leaves(unsigned state,float day,float grade){
 static const float palette[][3]={{.39f,.22f,.09f},{.56f,.32f,.09f},{.36f,.31f,.12f},
  {.54f,.43f,.16f},{.31f,.19f,.10f},{.50f,.20f,.065f},{.68f,.46f,.12f},{.28f,.29f,.11f}};
 unsigned seed=(state&65535u)+1;
 float cleared=(state>>16)*.02f-2.f;
 float bias=leaf_random(&seed),density=leaf_random(&seed);
 int n=8+(int)(53*density*density);
 float centre=2.2f*leaf_random(&seed)-1.1f,width=.32f+.94f*leaf_random(&seed);
 float light=.24f+.76f*day;
 glBegin(GL_TRIANGLES);
 for(int j=0;j<n;j++){
  float a=leaf_random(&seed),b=leaf_random(&seed);
  float z=j%4?centre+width*(a-b):4*a-2;
  float spread=.23f+.61f*leaf_random(&seed);
  float x=.32f*(bias-.5f)+spread*(leaf_random(&seed)-.5f);
  float turn=leaf_random(&seed)*6.283185f,len=.038f+.058f*leaf_random(&seed);
  float fat=.26f+.44f*leaf_random(&seed),curl=.007f+.018f*leaf_random(&seed);
  const float *c=palette[(int)(leaf_random(&seed)*8)];
  if(z<cleared || z>2.f)continue;
  float dx=len*cosf(turn),dz=len*sinf(turn),y=z*grade+j*.00021f;
  glColor3f(.12f*light,.105f*light,.08f*light);
  glVertex3f(x-dx,y,z-dz);glVertex3f(x+dz*fat,y,z-dx*fat);glVertex3f(x+dx,y,z+dz);
  for(int side=-1;side<=1;side+=2){
   float shade=light*(side==1?.81f:1.f);
   float u=x+side*dz*fat,v=z-side*dx*fat;
   glColor3f(c[0]*shade,c[1]*shade,c[2]*shade);
   glVertex3f(x-dx*side,y+.007f,z-dz*side);
   glVertex3f(u,y+.003f,v);
   glVertex3f(x,y+curl,z);
   glVertex3f(x,y+curl,z);
   glVertex3f(u,y+.003f,v);
   glVertex3f(x+dx*side,y+.014f,z+dz*side);
  }
 }
 glEnd();
}

/* Work tickets share a counter-relative anchor with the clerk's animation. */
static void counter_ticket(int model,int step){
 if(model==33){
  int books=(step>=1 && step<=3)?step:3;
  for(int i=0;i<books;i++){
   glPushMatrix();glTranslatef(0,i*.065f,0);glRotatef(i*9.f-8.f,0,1,0);
   for(int j=0;j<=1;j++)
    market_panel(0,j*.055f,0,.13f,.008f,.17f,.12f+.23f*i,.29f,.34f-.11f*i);
   market_panel(0,.008f,0,.122f,.047f,.163f,.91f,.84f,.68f);
   market_panel(-.126f,.004f,0,.008f,.056f,.17f,.12f+.23f*i,.29f,.34f-.11f*i);
   market_panel(-.083f,.063f,-.12f,.028f,.002f,.031f,.96f,.92f,.85f);
   glPopMatrix();
  }
 }else if(model==34 && step<3){
  for(int i=-1;i<=1;i++){
   float x=i*.188f,h=.036f+.012f*i;
   market_panel(x,0,0,.083f,h,.047f,.48f,.62f,.48f);
   market_panel(x,h,0,.074f,.002f,.038f,.72f,.78f,.64f);
   market_panel(x,0,0,.017f,h+.004f,.05f,.92f,.75f,.36f);
  }
 }else if(model==35){
  market_panel(0,0,0,.18f,.085f,.12f,.09f,.11f,.16f);
  for(int i=0;i<4;i++){
   market_panel(.12f-.08f*i,.086f,.02f,.039f,.008f,.075f,.97f,.68f,.23f);
   market_panel(.12f-.08f*i,.095f,.05f,.026f,.002f,.011f,.32f,.15f,.11f);
  }
  market_panel(.15f,.008f,.122f,.014f,.03f,.005f,.16f,.88f,.47f);
 }else if(model==37){
  for(int i=0;i<(step==1?1:3);i++){
   float h=.014f*i;
   market_panel(.015f*i,h,0,.153f,.013f,.084f,.96f,.89f,.72f);
   market_panel(.015f*i,h+.013f,.01f,.055f,.001f,.022f,.99f,.98f,.94f);
   if(step)market_panel(.12f+.015f*i,h+.013f,-.05f,.018f,.001f,.02f,.19f,.36f,.62f);
  }
 }else{
  market_panel(0,0,0,.15f,.024f,.195f,.27f,.19f,.12f);
  market_panel(0,.024f,0,.132f,.003f,.18f,.99f,.97f,.88f);
  market_panel(0,.027f,-.155f,.065f,.014f,.023f,.56f,.61f,.64f);
  for(int i=0;i<5;i++)
   market_panel(-.015f,.027f,-.08f+i*.04f,.088f,.002f,.004f,.27f,.34f,.39f);
  if(step>=2)market_panel(.075f,.028f,.135f,.038f,.003f,.018f,.22f,.49f,.34f);
  market_panel(.175f,0,0,.008f,.015f,.105f,.11f,.24f,.41f);
 }
}

/* Wheeled curb cart. A mast lifts the clamp before the rotary head tips
   it over the hopper. The loose lid swings away from the opening. */
static void curb_cart(struct gpu_scene *s,float day,float pose,float reach){
 float t=pose-31.f;
 float lift=t<0.f?0.f:fminf(1.f,fminf(t,1.f-t)*3.35f);
 lift=lift*lift*(3.f-2.f*lift);
 float tip=fmaxf(0.f,fminf(1.f,(fminf(t,1.f-t)-.28f)*6.f));
 tip=tip*tip*(3.f-2.f*tip);
 glPushMatrix();
 body_finish(s,day,0);
 if(t>=0.f){
  float y=.58f+lift*2.54f,arm=reach+(1.48f-reach)*lift-.63f*tip;
  for(int i=-1;i<=1;i+=2){
   market_panel(1.1f,.55f,i*.23f,.064f,y-.49f,.048f,.39f,.42f,.44f);
   market_panel((arm+1.1f)*.5f,y-.06f,i*.23f,fabsf(arm-1.1f)*.5f+.05f,.12f,.046f,.93f,.51f,.06f);
  }
  glTranslatef(arm,y,0);glRotatef(tip*138.f,0,0,1);
  for(int i=-1;i<=1;i+=2)
   market_panel(0,-.055f,i*.326f,.27f,.11f,.026f,.94f,.49f,.035f);
  glTranslatef(0,-.58f,0);
 }
 /* Tapered molded shell with an open mouth, stiffening ribs and axle. */
 for(int i=-1;i<=1;i+=2){
  glPushMatrix();glTranslatef(.22f,0,i*.267f);glRotatef(90,0,1,0);
  rolling_wheel(0,.111f,0,.046f,0);glPopMatrix();
  glPushMatrix();glTranslatef(i*.26f,.11f,0);glRotatef(-i*4.f,0,0,1);
  market_panel(0,0,0,.018f,.867f,.29f,.08f,.255f,.21f);
  for(int j=-1;j<=1;j+=2)
   market_panel(0,.14f,j*.194f,.032f,.68f,.021f,.105f,.32f,.26f);
  glPopMatrix();
  glPushMatrix();glTranslatef(0,.11f,i*.26f);glRotatef(90,0,1,0);
  glRotatef(i*2.f,0,0,1);
  market_panel(0,0,0,.022f,.86f,.31f,.09f,.29f,.23f);
  glPopMatrix();
  market_panel(i*.33f,.9f,0,.035f,.088f,.32f,.12f,.35f,.28f);
  market_panel(0,.9f,i*.3f,.34f,.088f,.03f,.11f,.32f,.25f);
  market_panel(.36f,.83f,i*.21f,.056f,.18f,.022f,.10f,.28f,.24f);
  market_panel(.313f,.7f,i*.206f,.02f,.085f,.055f,.94f,.77f,.40f);
 }
 market_panel(0,.11f,0,.28f,.043f,.26f,.05f,.13f,.11f);
 market_panel(.405f,.975f,0,.031f,.042f,.24f,.075f,.19f,.17f);
 glTranslatef(-.355f,.99f,0);glRotatef(111.f*tip,0,0,1);
 market_panel(.357f,0,0,.367f,.05f,.34f,.09f,.13f,.14f);
 for(int i=-1;i<=1;i+=2)market_panel(.34f,.049f,.19f*i,.26f,.022f,.035f,.16f,.19f,.18f);
 end_body_finish(s);glPopMatrix();
}

static void market_people(struct gpu_scene *s,const float *actors,unsigned count,int weather,float age,float eye_x,float eye_y,float eye_z,int rich_light,float day,float sun_angle,float focal_pixels,float haze,const struct river_frustum *view){
 static const float coats[][3]={{.87f,.47f,.12f},{.13f,.44f,.49f},{.49f,.25f,.39f},{.32f,.34f,.49f},{.43f,.42f,.25f},{.87f,.77f,.57f},{.63f,.16f,.18f},{.26f,.39f,.63f},{.76f,.64f,.71f}};
 struct traffic_batch batch;batch.count=0;
 const float *lit_cars[96];int lit_count=0;
 float leash_hand[3]={0.f,0.f,0.f};
 for(unsigned i=0;i<count;i++){
  const float *p=actors+9*i;
  int kind=(int)p[0];
  float pose=p[5],travel=i<s->wheel_count?s->wheel_travel[i]:0.f;
  int duty=kind==0 && pose>=240.f && pose<554.f?(int)(pose-200.f)/20:0;
  if(duty)pose-=200.f+20.f*duty;
  int active=(int)i==s->motion_actor;
  int road_vehicle=kind==5 || (kind>=10 && kind<=12) || kind==14 || kind==15 ||
                  (kind>=17 && kind<=19) || (kind>=22 && kind<=25) || kind==61 || kind==62;
  if(road_vehicle && !active){
   /* Covers a turning semi, including its shadow, spray and brake lights. */
   float radius=kind==12?20.f:kind==11?12.f:8.f;
   struct river_bounds vehicle={.center={p[1],p[2],p[3]},.extent={radius,radius,radius}};
   if(river_outside_view(view,&vehicle,0)){s->offscreen_vehicles++;continue;}
   if(lit_count<96 && day<.66f && ((int)pose&2) && !((int)pose&256))lit_cars[lit_count++]=p;
  }
  /* Keep the handler even if only the dog is visible. Casualty rigs
   * can extend beyond an ordinary walking pose. */
  if(!active && kind==0 && pose<100.f && !(i+1<count && (int)actors[9*(i+1)]==7)){
   struct river_bounds walker={.center={p[1],p[2]+1.f,p[3]},.extent={2.f,2.f,2.f}};
   if(river_outside_view(view,&walker,0))continue;
  }
  float fork=active?s->fork_angle:0,door=active?s->door_angle:0;
  glPushMatrix();glTranslatef(p[1]-eye_x,p[2]-eye_y,p[3]-eye_z);
  if(kind<=1 && pose!=40.f && pose<100.f){
   glPushAttrib(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT|GL_ENABLE_BIT|GL_LIGHTING_BIT);
   glShadeModel(GL_SMOOTH);
   glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);
   glBegin(GL_TRIANGLE_FAN);glColor4f(.09f,.08f,.07f,.38f);glVertex3f(0,.012f,0);
   glColor4f(.10f,.09f,.08f,0);
   for(int k=0;k<=24;k++){float a=k*.2617994f;float x=.39f*cosf(a),z=.41f*sinf(a);glVertex3f(x,.012f+x*p[7]+z*p[8],z);}
   glEnd();glPopAttrib();
  }
  glRotatef(p[4],0,1,0);
  if(road_vehicle || kind==13 || kind==57 || kind==9 || (kind>=39 && kind<=43)){
   /* Rotate a rigid chassis on its longitudinal grade. */
   float yaw=p[4]*.017453293f;
   float grade=fminf(.85f,fmaxf(-.85f,kind==12?p[7]:p[7]*sinf(yaw)+p[8]*cosf(yaw)));
   glRotatef(-atanf(grade)*57.29578f,1,0,0);
   if(kind!=12)glRotatef(atanf(p[7]*cosf(yaw)-p[8]*sinf(yaw))*57.29578f,0,0,1);
   float width=(kind==13 || kind==57 || kind==19)?.40f:kind==11||kind==12?1.35f:1.05f;
   float length=(kind==13 || kind==57 || kind==19)?1.12f:kind==11?5.7f:kind==12?7.8f:kind==5?2.9f:2.3f;
   glPushAttrib(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT|GL_ENABLE_BIT|GL_LIGHTING_BIT);
   glShadeModel(GL_SMOOTH);
   glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);
   if(rich_light && day>.15f && weather==0){
    // In chassis coordinates so the projected penumbra follows the road grade.
    float reach=fminf(2.5f,width/(.13f+.83f*day));
    float x=reach*cosf(sun_angle+yaw),z=reach*sinf(sun_angle+yaw);
    glBegin(GL_TRIANGLE_FAN);
    glColor4f(.03f,.03f,.04f,.46f*day);glVertex3f(x,.021f,z);
    glColor4f(.03f,.03f,.04f,0);
    for(int j=0;j<=16;j++){
     float a=j*.3926991f;
     glVertex3f(x+1.32f*width*cosf(a),.021f,z+1.28f*length*sinf(a));
    }
    glEnd();
   }
   glBegin(GL_TRIANGLE_FAN);glColor4f(.025f,.026f,.032f,.65f);glVertex3f(0,.025f,0);
   glColor4f(.04f,.04f,.045f,0);
   for(int j=0;j<=28;j++){float a=j*.2243995f;glVertex3f(width*cosf(a),.025f,length*sinf(a));}
   glEnd();glPopAttrib();
   if(active)glRotatef(-s->bank_angle,0,0,1);
   if((kind==13 || kind==57 || kind==19 || (kind>=39 && kind<=43)) && ((int)pose&32)){
    unsigned seed=((int)pose&128)?2u:2u*((unsigned)p[6]%32u)+4u;
    float anchors[2][3]={{0}};
    glPushMatrix();glTranslatef(0,kind==42?-.15f:-.03f,-.16f);
    glScalef(.89f+.022f*market_choice(seed,11,9),.87f,.87f);
    market_person_draw(&s->people[0],0,kind==57?12.5f:kind==13 && active?41.f+8.f*s->pedal_phase:40.f,market_dyes[market_choice(seed,2,20)],
                       ((int)((seed>>2)&15u)-7)*.009f,seed,anchors,NULL,NULL,0);
    glPopMatrix();
   }
  }
  if(kind<=1){
   unsigned identity=(unsigned)p[6],seed=identity&32767u;
   /* Rainwear is packed above the outdoor marker by pnw.foot_traffic. */
   unsigned gear=kind==0 && pose<14.f && (identity&(1u<<17))?(identity>>18)&3u:0;
   int shell=gear==2 || gear==3;
   static const unsigned shell_dyes[]={0,5,6,8,9,10,13,14,15,16};
   const float *coat=market_dyes[shell?shell_dyes[market_choice(seed,24,10)]:market_choice(seed,2,20)];
   float size=kind==1?.96f+.025f*seed:.87f+.016f*((seed>>7)&15u);
   float width=kind==1?1.02f:.89f+.022f*market_choice(seed,11,9);
   const float *rig=pose>=100.f && pose<196.f?&s->casualty[(int)pose-100][0][0]:NULL;
   if(rig){size=1.f;pose=12.f;}
   glScalef(width,size,size);
   if(kind==0 && pose>=20.f && pose<40.f){
    float lift=sinf((pose-20.f)*.5235988f);
    glTranslatef(0,.085f*lift*lift,0);
    glRotatef(8.f,1,0,0);
   }
   float anchors[2][3]={{0}};
   /* Render-only glance and speaking bits. Reuse the avatar neck rig
    * without changing stride, shoe anchors or the simulated heading. */
   float glance[7]={1,0,0,0,0,0,0};
   const float *motion=(identity&65536u)?s->avatar_motion:NULL;
   if(kind==0 && duty<10 && !rig && (identity&(1u<<17)) && (identity>>20)){
    int side=(int)((identity>>20)&1u)-(int)((identity>>21)&1u);
    glance[3]=side*(shell?.14f:.38f);
    if(identity&(1u<<22))glance[6]=.057f*sinf(age*9.f)+.031f*sinf(age*5.f);
    motion=glance;
   }
   /* The actor shader samples GL_LIGHT0. Match the warm room light
    * on nearby people without brightening walkers out on the street. */
   int indoor=0;
   for(unsigned lamp=0;lamp<s->street_lamp_count;lamp++){
    const float *q=s->street_lamps[lamp];
    if(q[3]!=.5f)continue;
    float dx=q[0]-p[1],dz=q[2]-p[3],dy=q[1]-p[2];
    if(dy>1.f && dy<2.5f && dx*dx+dz*dz<12.f){indoor=1;break;}
   }
   if(indoor){
    glPushAttrib(GL_LIGHTING_BIT);
    glLightfv(GL_LIGHT0,GL_AMBIENT,(GLfloat[]){.78f,.68f,.58f,1.f});
   }
   unsigned lod=0;
   if(kind==0 && pose<14.f && !active && !(identity&65536u)){
    const float *forward=view->normal[0];
    float depth=(p[1]-eye_x)*forward[0]+(p[2]-eye_y)*forward[1]+(p[3]-eye_z)*forward[2];
    lod=walker_lod(depth-2.f,focal_pixels,fmaxf(width,size));
   }
   market_person_render(&s->people[kind==0 && (seed&1)],kind,pose,kind==1?coats[3+seed]:coat,
                      kind==1?0.f:((int)((seed>>2)&15u)-7)*.009f,kind==0?seed:0,anchors,motion,rig,shell,lod,duty,age);
   if(indoor)glPopAttrib();
   /* Tools and cargo share the interpolated walker transform and LOD. */
   if(duty==16 && !rig){
    struct workstroke w=field_stroke(duty,age,pose);
    glPushMatrix();glTranslatef(0,w.y,w.z);glRotatef(w.pitch*57.29578f,1,0,0);
    /* Rolled rim and enamel body. The stream falls vertically from the rose. */
    glBegin(GL_QUAD_STRIP);
    for(int j=0;j<=20;j++){
     float a=j*.314159f,t=.8f+.2f*cosf(a);
     glColor3f(.09f*t,.39f*t,.32f*t);
     glVertex3f(.115f*cosf(a),-.265f,.15f*sinf(a));
     glVertex3f(.105f*cosf(a),-.065f,.14f*sinf(a));
    }
    glEnd();
    glBegin(GL_TRIANGLE_FAN);glColor3f(.04f,.12f,.105f);
    glVertex3f(0,-.067f,0);
    for(int j=0;j<=20;j++)glVertex3f(.105f*cosf(j*.314159f),-.067f,.14f*sinf(j*.314159f));
    glEnd();
    glPushMatrix();
    market_panel(0,-.015f,0,.017f,.03f,.147f,.33f,.44f,.36f);
    for(int i=-1;i<=1;i+=2)market_panel(0,-.094f,.14f*i,.017f,.081f,.014f,.33f,.44f,.36f);
    glTranslatef(0,-.23f,.12f);glRotatef(-19,1,0,0);
    market_panel(0,-.024f,.15f,.024f,.048f,.16f,.23f,.42f,.35f);
    market_panel(0,-.045f,.31f,.047f,.091f,.032f,.54f,.55f,.47f);
    glPopMatrix();
    if(w.pitch>.48f){
     glTranslatef(0,-.126f,.44f);glRotatef(-w.pitch*57.29578f,1,0,0);
     glBegin(GL_LINES);glColor3f(.54f,.72f,.73f);
     for(int j=0;j<32;j++){
      float t=fmodf(age*2.6f+j*.618f,1.f),x=.053f*sinf(19.f*j);
      glVertex3f(x,-.41f*t*t,.11f*t);glVertex3f(x,-.41f*t*t-.031f,.11f*t+.005f);
     }
     glEnd();
    }
    glPopMatrix();
   }else if(duty>=11 && duty<=14 && !rig){
    struct workstroke w=field_stroke(duty,age,pose);
    glPushMatrix();glTranslatef(0,w.y,w.z);glRotatef(w.pitch*57.29578f,1,0,0);
    float length=duty==12?.85f:duty==14?.38f:.62f;
    market_panel(0,-.019f,(length-.19f)*.5f,.019f,.038f,(length+.19f)*.5f,.52f,.32f,.14f);
    if(duty==12){
     market_panel(0,-.042f,length,.106f,.046f,.163f,.26f,.29f,.28f);
     market_panel(0,-.041f,length+.164f,.093f,.023f,.017f,.63f,.66f,.61f);
    }else if(duty==13){
     market_panel(0,-.129f,.37f,.011f,.123f,.349f,.59f,.63f,.64f);
     for(int j=0;j<15;j++)market_panel(0,-.144f,.04f+j*.045f,.01f,.018f,.012f,.34f,.36f,.34f);
    }else{
     market_panel(0,-.091f,length,.045f,.164f,.052f,.24f,.25f,.24f);
     if(duty==11)market_panel(0,-.148f,length,.021f,.077f,.102f,.57f,.58f,.54f);
    }
    glPopMatrix();
   }else if((duty==10 || duty==17) && !rig){
    /* Broken bark ridges follow the taper between the two cut ends. */
    struct workstroke w=field_stroke(duty,age,pose);
    glPushMatrix();glTranslatef(0,w.y,w.z);
    glBegin(GL_QUAD_STRIP);
    for(int j=0;j<=14;j++){
     float a=j*.448799f,y=.124f*cosf(a),z=.124f*sinf(a);
     float t=.71f+.16f*cosf(a)+.21f*(j%2);
     glColor3f(.42f*t,.24f*t,.12f*t);glNormal3f(0,cosf(a),sinf(a));
     glVertex3f(-.97f,y,z);glVertex3f(.97f,y*.87f,z*.87f);
    }
    glEnd();
    glBegin(GL_QUADS);
    for(int j=0;j<112;j++){
     float a=j*2.4f, start=-.957f+1.58f*(.5f+.5f*sinf(5.32f*j));
     float length=.13f+.085f*(1.f+cosf(2.14f*j)),t=.79f+.13f*cosf(.31f*j);
     glColor3f(.42f*t,.24f*t,.12f*t);glNormal3f(0,cosf(a),sinf(a));
     for(int k=0;k<4;k++){
      float x=start+length*(k==1 || k==2),r=.118f-.0083f*x;
      float angle=a+(k>1?.048f+.025f*cosf(j):0.f)+(k==1 || k==2?.04f:0.f);
      glVertex3f(x,r*cosf(angle),r*sinf(angle));
     }
    }
    glEnd();
    for(int side=-1;side<=1;side+=2){
     float radius=side==1?.108f:.124f;
     glBegin(GL_TRIANGLE_FAN);glNormal3f(side,0,0);glColor3f(.78f,.53f,.26f);
     glVertex3f(side*.97f,0,0);
     for(int j=0;j<=14;j++){
      float a=j*side*.448799f;
      glVertex3f(side*.97f,radius*cosf(a),radius*sinf(a));
     }
     glEnd();
    }
    for(int side=-1;side<=1;side+=2){
     for(int k=1;k<=5;k++){
      float radius=k*(side==1?.017f:.021f);
      glColor3f(.53f,.31f,.155f);
      glBegin(GL_LINE_LOOP);
      for(int j=0;j<16;j++){
       float a=j*.392699f;
       glVertex3f(side*.971f,radius*cosf(a),radius*sinf(a));
      }
      glEnd();
     }
    }
    glPopMatrix();
   }else if(duty>=7 && duty<=9 && !rig){
    postal_carton(0,.88f,.354f);
    if(duty==8)postal_carton(0,1.143f,.354f);
   }
   if(i+1<count && (int)actors[9*(i+1)]==7){
    float yaw=p[4]*.017453293f,gx=width*anchors[0][0],gz=size*anchors[0][2];
    float dx=gx*cosf(yaw)+gz*sinf(yaw),dz=gz*cosf(yaw)-gx*sinf(yaw);
    leash_hand[0]=p[1]+dx;leash_hand[1]=p[2]+size*anchors[0][1]+p[7]*dx+p[8]*dz;leash_hand[2]=p[3]+dz;
   }
   if(kind==1 && !rig)fishmonger_apron();
   if(gear && s->people[seed&1].program){
    if(shell)rain_shell(anchors[1],coat,gear==3,pose,day);
    else rain_umbrella(seed,anchors,day);
   }
   if(!rig && kind==0 && (identity&32768u)){
    glPushMatrix();glTranslatef(anchors[0][0]+.19f,anchors[0][1]-1.06f,anchors[0][2]-.15f);
    market_flowers();glPopMatrix();
   }
   if(!rig && !shell && kind==0)walker_hair(s,seed,pose,motion,anchors);
  }else if(kind==60){
   int examiner=(int)p[6]==2;
   street_vehicle(s,day,1,examiner?3:2,2,travel);
   body_finish(s,day,0);
   if(examiner)market_panel(0,1.12f,-.78f,.95f,1.20f,1.4f,.20f,.23f,.28f);
   else market_panel(0,1.12f,-.78f,.95f,1.20f,1.4f,.92f,.94f,.91f);
   for(int side=-1;side<=1;side+=2){
    if(examiner)market_panel(side*.953f,1.42f,-.78f,.006f,.09f,1.4f,.76f,.72f,.58f);
    else market_panel(side*.953f,1.42f,-.78f,.006f,.12f,1.4f,.08f,.3f,.54f);
   }
   end_body_finish(s);
   float flash=pose<.5f?.95f:.16f;
   for(int side=-1;side<=1;side+=2)
    market_panel(side*.58f,2.32f,.35f,.23f,.10f,.10f,flash,flash*(examiner?.51f:.04f),flash*.05f);
  }else if(road_vehicle){
   glPushMatrix();
   if((int)pose&16){
    glRotatef(4.f,0,0,1);
    glScalef(1.02f,.94f,.91f);
   }
   if((weather==2 || weather==5) && hypotf(p[1]-eye_x,p[3]-eye_z)<(rich_light?100.f:45.f)){
    int lamps=(int)pose;
    float rear=kind==12?8.f:kind==11?5.6f:kind==5?2.8f:kind==19?1.f:2.15f;
    float track=kind==19?.10f:kind==11||kind==12?.94f:.78f;
    float speed=((lamps>>9)&15)/15.f;
    glPushAttrib(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT|GL_ENABLE_BIT|GL_CURRENT_BIT);
    glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);
    /* A single batch of soft diamonds. Match the lamp on each side, even
     * when a turn signal is flashing under braking. */
    static const float rim[][2]={{1,0},{.71f,.71f},{0,1},{-.71f,.71f},{-1,0},{-.71f,-.71f},{0,-1},{.71f,-.71f},{1,0}};
    glBegin(GL_TRIANGLES);
    for(int side=-1;side<=1;side+=2){
     int flash=lamps&(side<0?4:8);
     if(flash || (lamps&3)){
      float streak=rich_light?2.35f:1.25f;
      for(int k=0;k<8;k++){
       glColor4f(1.f,flash?.50f:.03f,.018f,flash?.55f:(lamps&1)?.49f:.22f);
       glVertex3f(side*track,.075f,-rear-.35f);
       glColor4f(.64f,flash?.29f:.025f,.015f,0.f);
       for(int j=k;j<=k+1;j++)glVertex3f(side*track+.34f*rim[j][0],.075f,-rear-.75f+streak*rim[j][1]);
      }
     }
     if(lamps&64){
      int drops=2+(int)((rich_light?7:2)*speed);
      for(int k=0;k<drops;k++){
       float t=fmodf(age*1.8f+k*.271f+side*.12f+.12f,1.f);
       float cx=side*(track+(.15f+.43f*speed)*t),cy=.12f+.56f*speed*t;
       float cz=-rear-(.65f+2.7f*speed)*t,r=.09f+(.12f+.42f*speed)*t;
       float alpha=(weather==5?.26f:.16f)*(.25f+.75f*speed)*(1.f-t);
       for(int j=0;j<8;j+=2){
        glColor4f(.74f,.79f,.82f,alpha);glVertex3f(cx,cy,cz);
        glColor4f(.79f,.83f,.86f,0.f);
        glVertex3f(cx+r*rim[j][0],cy+r*rim[j][1],cz);
        glVertex3f(cx+r*rim[j+2][0],cy+r*rim[j+2][1],cz);
       }
      }
     }
    }
    glEnd();
    glPopAttrib();
   }
   unsigned slot=vehicle_slot(kind);
   unsigned paint=(unsigned)p[6];
   int disabled=((int)pose&256)!=0;
   float front_axle=0.f;
   if(disabled){
    for(int j=0;j<fleet_wheels[slot].count;j++)front_axle=fmaxf(front_axle,fleet_wheels[slot].axle[j]);
    if(s->fleet_program){glUseProgram(s->fleet_program);glUniform1f(s->crush_axle,front_axle);glUseProgram(0);}
   }
   if(kind==12 && s->fleet_program){
    glUseProgram(s->fleet_program);glUniform1f(s->trailer_grade,fmaxf(-.45f,fminf(.45f,p[8])));glUseProgram(0);
   }
   int sedan=kind==10 || kind==14 || kind==15 || kind==17 || kind==18 || (kind>=22 && kind<=25) || kind==61;
   int commercial=kind==5 || kind==11 || kind==12;
   /* Include the wheelbase when a long vehicle is nearly side-on. */
   float range=hypotf(p[1]-eye_x,p[3]-eye_z);
   float pixels=(commercial?2.6f:2.f)*focal_pixels;
   if(commercial && range>1.f){
    float across=fabsf((p[1]-eye_x)*cosf(p[4]*.017453293f)-(p[3]-eye_z)*sinf(p[4]*.017453293f));
    pixels+=focal_pixels*(kind==12?4.f:kind==11?3.f:1.f)*across/range;
   }
   if(kind==5 && ((int)pose>>14)>=4 && (active || range<110.f))
    city_truck(s,day,(int)pose,travel,age);
   else if((sedan || commercial) && !active && !disabled && !((int)pose&16) &&
      range*(rich_light?13.f:22.f)>pixels){
    /* Preserve fixed-function fog and the original path on older GPUs. */
    struct traffic_batch *stream=weather!=4 && traffic_program_ready(s)?&batch:NULL;
    if(stream)traffic_frame(stream,p,eye_x,eye_y,eye_z);
    if(commercial)distant_commercial(stream,kind,paint,(int)pose,day);
    else distant_car(stream,kind,paint,(int)pose,day);
   }
   else if(kind==5 && ((int)pose>>14)){
    int service=(int)pose>>14;
    street_vehicle(s,day,1,service==1?8:2,(int)pose,travel);
    body_finish(s,day,service==3 && ((int)pose&12));
    if(service==3){
     /* Utility ladder rack, amber beacon and side lockers. */
     for(int i=-1;i<=1;i+=2){
      market_panel(i*.32f,2.16f,-.67f,.035f,.04f,1.54f,.75f,.78f,.76f);
      market_panel(0,2.07f,-.7f+i*.99f,.73f,.09f,.055f,.19f,.21f,.24f);
      market_panel(i*.95f,.82f,-1.f,.04f,.23f,1.f,.52f,.57f,.59f);
     }
     for(int i=-5;i<=5;i++)market_panel(0,2.16f,-.67f+i*.28f,.30f,.025f,.025f,.66f,.71f,.76f);
     market_panel(.85f,1.89f,-1.48f,.06f,.14f,.22f,.16f,.17f,.19f);
    }
    if(service==1){
     market_panel(0,.78f,-.95f,1.02f,1.68f,1.67f,.15f,.39f,.26f);
     market_panel(0,.78f,-2.62f,.83f,1.19f,.04f,.08f,.16f,.15f);
     market_panel(0,.67f,-2.62f,.99f,.20f,.19f,.87f,.51f,.11f);
    }
    for(int i=-1;i<=1;i+=2){
     market_panel(i*(service==1?1.025f:.94f),1.21f,-.9f,.011f,.14f,1.20f,.97f,.62f,.14f);
    }
    end_body_finish(s);
    float amber=((int)pose&12)?1.f:.13f+.24f*day;
    for(int i=-1;i<=1;i+=2)
     market_panel(i*.55f,2.16f,.29f,.14f,.11f,.09f,amber,.53f*amber,.015f);
    if(service==3 && ((int)pose&8192))
     market_panel(.92f,1.92f,-1.48f,.018f,.075f,.18f,.93f,.96f,1.f);
   }
   else if((disabled || paint<32 || kind>=17 || kind==12) && s->vehicle_mesh[slot])hinged_vehicle(s,slot,paint%32,(int)pose,kind==19?fork:door,travel);
   else if(kind==19)trail_bike(fork,0.f,travel);
   else if(kind==11 || kind==12)heavy_vehicle(s,day,kind,(int)pose,travel);
   else street_vehicle(s,day,kind==5,paint%32,(int)pose,travel);
   if(disabled){
    if(s->fleet_program){glUseProgram(s->fleet_program);glUniform1f(s->crush_axle,0.f);glUseProgram(0);}
    wreck_smoke(age,front_axle,kind==12||kind==11?1.85f:.94f);
   }
   if(kind==17 && ((int)pose>>14)==3){
    body_finish(s,day,0);
    glPushMatrix();glTranslatef(0,.05f,2.70f);glRotatef(13.f,0,1,0);
    market_panel(0,0,0,1.23f,.56f,.10f,.94f,.48f,.09f);
    market_panel(0,0,.10f,1.23f,.09f,.03f,.12f,.16f,.17f);
    glPopMatrix();end_body_finish(s);
   }
   if(kind==14 && ((int)pose&8192)){
    /* Amber taxi lamp with a checker band, legible from the chase camera. */
    market_panel(0,1.33f,0,.43f,.18f,.15f,.11f,.10f,.09f);
    market_panel(0,1.51f,0,.39f,.21f,.13f,1.f,.72f,.08f);
    for(int i=-4;i<=4;i++)
     market_panel(i*.08f,1.535f+(i&1)*.08f,0,.04f,.08f,.134f,.08f,.07f,.06f);
   }
   if(kind==62){
    body_finish(s,day,0);
    market_panel(0,1.23f,-.96f,.24f,.52f,.30f,.28f,.30f,.29f);
    glPushMatrix();glTranslatef(0,1.62f,-1.68f);glRotatef(17.f,1,0,0);
    market_panel(0,0,0,.12f,.12f,1.1f,.91f,.62f,.13f);glPopMatrix();
    market_panel(0,.56f,-2.65f,.72f,.10f,.23f,.27f,.28f,.29f);
    end_body_finish(s);
    for(int side=-1;side<=1;side+=2){
     float amber=fmodf(age*3.f+(side+1)*.25f,1.f)<.5f?1.f:.45f;
     market_panel(side*.49f,1.95f,0,.22f,.085f,.10f,amber,.47f*amber,.02f);
    }
   }
   if(kind==12 && s->fleet_program){
    glUseProgram(s->fleet_program);glUniform1f(s->trailer_grade,0.f);glUseProgram(0);
   }
   if((int)pose&16 && kind<11){
    glTranslatef(.07f,.70f,1.6f);glRotatef(-17.f,1,0,0);
    market_panel(0,0,0,.80f,.06f,.48f,.25f,.23f,.22f);
   }
   glPopMatrix();
  }else if(kind==55){
   /* Timber A-frame oyster picnic shelters with a table and paired benches. */
   for(int side=-1;side<=1;side+=2){
    glPushMatrix();glTranslatef(side*1.10f,1.65f,0);glRotatef(side*34.f,0,0,1);
    market_panel(0,-1.95f,0,.10f,3.9f,2.22f,.47f,.36f,.25f);
    glPopMatrix();
    market_panel(side*.83f,.45f,0,.22f,.12f,1.67f,.57f,.42f,.27f);
   }
   market_panel(0,.78f,0,.55f,.12f,1.76f,.61f,.44f,.28f);
   for(int end=-1;end<=1;end+=2)market_panel(0,0,end*1.20f,.14f,.78f,.16f,.35f,.27f,.19f);
  }else if(kind==53){
   market_body(0,2,0,14.f,7.f,93.f,.13f,.21f,.28f);
   for(int deck=0;deck<7;deck++){
    float length=78.f-deck*2.2f,width=13.5f-deck*.45f;
    market_panel(0,8.f+3.f*deck,0,width,1.5f,length,.88f,.89f,.86f);
    for(int side=-1;side<=1;side+=2)
     market_panel(side*width,8.2f+3.f*deck,0,.08f,.57f,length*.94f,.18f,.29f,.33f);
   }
   market_body(0,31,-15,3.4f,4.8f,6.f,.28f,.34f,.39f);
  }else if(kind==54){
   for(int car=-1;car<=1;car++){
    float along=car*19.f;
    market_body(0,1.85f,along,1.43f,1.84f,9.35f,.73f,.75f,.72f);
    for(int side=-1;side<=1;side+=2){
     for(int j=-4;j<=4;j++)market_panel(side*1.43f,2.5f,along+j*1.8f,.025f,.47f,.68f,.15f,.26f,.31f);
     market_panel(side*1.4f,1.15f,along,.03f,.19f,8.85f,.18f,.36f,.46f);
    }
   }
  }else if(kind==51){
   market_body(0,.35f,0,1.8f,.85f,1.4f,.77f,.75f,.67f);
   for(int n=0;n<80;n++){
    float a=n*2.4f,r=sqrtf((n+.5f)/80.f);
    market_body(1.72f*r*cosf(a),.36f+.84f*sqrtf(1-r*r),1.34f*r*sinf(a),.13f,.055f,.09f,.88f,.86f,.80f);
   }
  }else if(kind==52){
   for(int side=-1;side<=1;side+=2){
    glPushMatrix();glTranslatef(side*9.f,12.f,0);
    market_panel(0,0,0,.24f,.24f,35.f,.27f,.35f,.33f);
    market_panel(0,6,0,.24f,.24f,35.f,.28f,.36f,.34f);
    for(int j=0;j<10;j++){
     glPushMatrix();glTranslatef(0,3.f,j*7.f-31.5f);glRotatef(j%2?49.f:-49.f,1,0,0);
     market_panel(0,0,0,.16f,4.6f,.16f,.32f,.41f,.38f);glPopMatrix();
    }
    glPopMatrix();
   }
  }else if(kind==49){
   market_panel(0,1.f,0,.025f,1.f,.025f,.92f,.88f,.78f);
   market_panel(.22f,1.86f,0,.22f,.15f,.014f,.88f,.20f,.14f);
  }else if(kind==50){
   market_body(0,.05f,0,.055f,.055f,.055f,.99f,.98f,.94f);
  }else if(kind==45){
   draw_quad_tree(s,(int)pose);
  }else if(kind==46){
   float r=.46f,g=.31f,b=.18f;
   market_body(0,1.9f,0,1.18f,1.63f,.89f,r,g,b);
   market_body(0,3.66f,.2f,.89f,.88f,.72f,r,g,b);
   market_body(0,3.61f,.92f,.26f,.25f,.40f,r,g,b);
   for(int side=-1;side<=1;side+=2){
    market_body(side*.31f,3.89f,.84f,.12f,.09f,.08f,.16f,.15f,.13f);
    market_body(side*1.06f,1.69f,.36f,.36f,1.04f,.44f,r,g,b);
    market_body(side*.61f,.44f,.56f,.53f,.41f,.90f,r,g,b);
   }
  }else if(kind==47){
   market_body(0,.56f,0,.43f,.58f,.43f,.48f,.32f,.18f);
   for(int i=0;i<2;i++)market_body(0,.30f+i*.49f,0,.45f,.04f,.45f,.23f,.24f,.23f);
  }else if(kind==48){
   glTranslatef(pose*.5f,0,0);glScalef(pose/7.f,1,1);
   market_panel(0,1.1f,0,3.5f,1.1f,.24f,.20f,.28f,.25f);
   for(int i=-3;i<=3;i++)market_panel(i,1.1f,.27f,.08f,1.1f,.07f,.38f,.43f,.37f);
  }else if(kind==44){
   glRotatef(-pose,1,0,0);glRotatef(-p[6],0,0,1);
   body_finish(s,day,0);
   for(int side=-1;side<=1;side+=2){
    market_body(side*1.15f,.25f,0,.35f,.32f,3.16f,.60f,.66f,.68f);
    for(int end=-1;end<=1;end+=2)market_panel(side*.92f,.45f,end*1.2f,.055f,.90f,.075f,.49f,.53f,.54f);
   }
   market_body(0,1.84f,-.44f,.79f,.80f,4.37f,.86f,.82f,.69f);
   market_body(0,2.03f,1.0f,.79f,.64f,1.20f,.18f,.31f,.35f);
   market_body(0,2.85f,.37f,6.3f,.16f,1.08f,.88f,.71f,.19f);
   market_body(0,2.02f,-3.95f,2.09f,.10f,.62f,.78f,.66f,.19f);
   market_body(0,2.63f,-3.99f,.12f,.95f,.61f,.86f,.73f,.25f);
   glPushMatrix();glTranslatef(0,1.88f,3.75f);glRotatef(age*1210.f,0,0,1);
   market_body(0,0,0,.12f,1.23f,.07f,.23f,.23f,.21f);glPopMatrix();
   end_body_finish(s);flight_lights(0,p[7]>0,age,day);
  }else if(kind>=39 && kind<=43){
   leisure_ride(kind,fork,travel);
  }else if(kind==35){
   body_finish(s,day,0);
   market_panel(0,0,0,7.3f,.08f,7.3f,.27f,.30f,.31f);
   for(int side=-1;side<=1;side+=2){
    market_panel(side*1.65f,.08f,0,.37f,.018f,2.85f,.96f,.95f,.84f);
    market_panel(side*6.9f,.08f,0,.15f,.018f,7.f,.91f,.77f,.28f);
    market_panel(0,.08f,side*6.9f,7.f,.018f,.15f,.91f,.77f,.28f);
   }
   market_panel(0,.08f,0,1.63f,.018f,.36f,.96f,.95f,.84f);
   end_body_finish(s);
  }else if((kind>=36 && kind<=38) || kind==56){
   body_finish(s,day,0);
   if(p[6]>=0){
    /* The boat position is offset 3.5 metres from its mapped finger pier. */
    market_panel(-3.5f,-.04f,0,.65f,.52f,5.6f,.46f,.39f,.30f);
    for(int end=-1;end<=1;end+=2){
     market_panel(-3.5f,-.65f,end*4.7f,.15f,1.55f,.15f,.30f,.28f,.25f);
     market_panel(-2.81f,.05f,end*3.1f,.06f,.27f,.33f,.15f,.17f,.17f);
    }
   }
   marina_craft(kind,pose,p[6]);
   end_body_finish(s);
  }else if(kind==32){
   market_panel(0,pose,0,1.64f,1.15f,5.9f,.74f,.45f,.14f);
   for(int side=-1;side<=1;side+=2)for(int end=-1;end<=1;end+=2)
    market_panel(side*.98f,0,end*4.8f,.05f,pose,.05f,.25f,.26f,.26f);
   market_panel(0,0,0,1.22f,.34f,5.9f,.93f,.65f,.14f);
  }else if(kind==33){
   market_panel(0,.83f,0,1.22f,1.05f,6.15f,.25f,.25f,.25f);
   market_panel(0,.66f,6.9f,1.14f,1.05f,1.72f,.88f,.65f,.13f);
   market_panel(0,1.70f,6.7f,.93f,1.39f,1.14f,.88f,.71f,.21f);
   market_panel(0,2.04f,7.86f,.76f,.72f,.03f,.16f,.25f,.30f);
   for(int side=-1;side<=1;side+=2)for(int j=0;j<3;j++)
    market_body(side*1.05f,.5f,j==0?-5.f:j==1?4.3f:7.5f,.26f,.50f,.50f,.09f,.09f,.10f);
  }else if(kind==34){
   const float c[]={p[6]>.5f?.21f:.63f,.32f,.24f};
   glUseProgram(s->fleet_program);
   freight_container(s,0,c,rich_light && hypotf(p[1]-eye_x,p[3]-eye_z)<100.f);
   glUseProgram(0);
  }else if(kind==30 || kind==31){
   int detail=rich_light && hypotf(p[1]-eye_x,p[3]-eye_z)<120.f;
   glUseProgram(s->fleet_program);
   if(s->fleet_program)glUniform1i(s->fleet_finish,-2);
   static const float freight_colors[][3]={{.56f,.21f,.13f},{.25f,.39f,.43f},{.40f,.46f,.32f},{.56f,.49f,.37f},{.25f,.32f,.45f}};
   if(kind==30)market_panel(0,.63f,0,1.54f,.60f,9.f,.22f,.21f,.20f);
   else{
    // A double-stack well car carries the bottom box between its trucks.
    market_panel(0,.33f,0,1.35f,.15f,6.16f,.26f,.22f,.18f);
    for(int side=-1;side<=1;side+=2){
     market_panel(side*1.33f,.34f,0,.095f,.51f,6.33f,.34f,.27f,.20f);
     market_panel(0,.76f,side*7.56f,1.36f,.23f,1.46f,.29f,.25f,.20f);
    }
   }
   for(int side=-1;side<=1;side+=2)for(int axle=-1;axle<=1;axle+=2)
    market_panel(side*.94f,.43f,axle*(kind==30?6.f:7.36f),.12f,.30f,1.45f,.13f,.14f,.14f);
   if(kind==30){
    /* A narrow engine hood leaves walkways down both sides of the cab. */
    const float orange[]={.76f,.30f,.064f},charcoal[]={.18f,.19f,.18f};
    if(s->fleet_program && detail)glUniform1i(s->fleet_finish,-4);
    market_panel(0,1.20f,-1.8f,1.04f,2.36f,5.85f,orange[0],orange[1],orange[2]);
    freight_section(3.14f,3.88f,1.06f,1.49f,-7.63f,-3.95f,-7.72f,-3.79f,charcoal);
    market_panel(0,1.20f,4.72f,1.48f,1.77f,1.08f,.80f,.34f,.08f);
    freight_section(2.97f,4.05f,1.48f,1.33f,3.64f,5.80f,3.72f,5.52f,orange);
    freight_section(4.05f,4.33f,1.45f,1.06f,3.60f,5.64f,3.65f,5.55f,charcoal);
    if(s->fleet_program)glUniform1i(s->fleet_finish,-2);
    freight_nose();
    market_panel(0,.28f,0,1.17f,.68f,3.36f,.16f,.17f,.17f);
    market_panel(0,.20f,8.66f,1.44f,.65f,.16f,.24f,.25f,.24f);
    for(int side=-1;side<=1;side+=2){
     market_panel(side*.96f,1.42f,7.73f,.12f,.16f,.08f,.95f,.87f,.63f);
     for(int k=0;k<3;k++)market_panel(side*1.36f,.32f+k*.27f,8.20f-k*.14f,.20f,.065f,.26f,.31f,.32f,.29f);
    }
    for(int side=-1;side<=1;side+=2){
     glColor3f(.15f,.23f,.27f);glBegin(GL_QUADS);
     glVertex3f(side*.07f,3.11f,5.78f);glVertex3f(side*1.26f,3.11f,5.78f);
     glVertex3f(side*1.17f,3.91f,5.57f);glVertex3f(side*.07f,3.91f,5.57f);
     glVertex3f(side*1.47f,3.11f,4.30f);glVertex3f(side*1.47f,3.11f,5.49f);
     glVertex3f(side*1.36f,3.91f,5.29f);glVertex3f(side*1.36f,3.91f,4.30f);glEnd();
     if(detail){
      for(int j=0;j<6;j++){
       float z=-3.15f+j*.98f;
       market_panel(side*1.048f,1.92f,z,.012f,1.33f,.015f,.33f,.17f,.07f);
       market_panel(side*1.07f,2.49f,z+.15f,.02f,.034f,.072f,.23f,.22f,.18f);
      }
      for(int j=0;j<12;j++)market_panel(side*1.49f,3.73f,-7.45f+j*.30f,.016f,.11f,.078f,.10f,.12f,.11f);
     }
     market_panel(side*1.05f,1.74f,-1.8f,.025f,.18f,5.85f,.93f,.70f,.23f);
     market_panel(side*1.43f,2.04f,-1.86f,.025f,.05f,6.19f,.88f,.70f,.32f);
     for(int post=0;post<8;post++)
      market_panel(side*1.43f,1.2f,-8.f+post*1.75f,.024f,.85f,.024f,.78f,.64f,.34f);
     for(int j=0;j<8;j++)
      market_panel(side*1.05f,2.34f,-6.7f+j*.48f,.025f,.79f,.17f,.24f,.25f,.23f);
    }
    market_panel(0,3.87f,5.62f,.18f,.19f,.035f,1,.95f,.70f);
    market_panel(0,3.56f,-.72f,.24f,.34f,.36f,.18f,.19f,.17f);
   }else{
    const float *c=freight_colors[(unsigned)p[6]%5];
    freight_container(s,.48f,c,detail);
    if((unsigned)p[6]%3)freight_container(s,3.071f,freight_colors[((unsigned)p[6]+2)%5],detail);
   }
   if(detail){
    for(int truck=-1;truck<=1;truck+=2)for(int side=-1;side<=1;side+=2){
     int axles=kind==30?3:2;
     for(int k=0;k<axles;k++){
      float z=truck*(kind==30?6.f:7.36f)+(k-(axles-1)*.5f)*1.55f;
      glBegin(GL_TRIANGLE_FAN);glColor3f(.24f,.23f,.21f);
      glVertex3f(side*.90f,.46f,z);
      for(int j=0;j<=16;j++){
       float a=j*.3926991f;
       glVertex3f(side*.87f,.46f+.46f*cosf(a),z+.46f*sinf(a));
      }
      glEnd();
     }
    }
    for(int end=-1;end<=1;end+=2)market_panel(0,.72f,end*9.16f,.19f,.22f,.36f,.23f,.18f,.14f);
   }
   glUseProgram(0);
  }else if(kind==29){
   market_panel(0,.22f,0,.66f,.58f,1.12f,.87f,.68f,.18f);
   market_panel(0,.80f,-.30f,.55f,.50f,.46f,.23f,.31f,.36f);
   market_panel(0,.23f,-2.95f,.76f,.21f,1.10f,.61f,.65f,.65f);
   market_panel(0,.42f,-2.95f,.69f,.66f,.96f,.36f,.47f,.58f);
   market_panel(0,.27f,-1.54f,.06f,.09f,.47f,.27f,.28f,.26f);
   for(int side=-1;side<=1;side+=2)for(int j=0;j<4;j++)
    market_body(side*.65f,.24f,.73f-j*1.30f,.15f,.24f,.24f,.08f,.08f,.09f);
  }else if(kind==28){
   int jet=(int)p[6]&2;
   glRotatef(-pose,1,0,0);glRotatef(32-((int)p[6]>>6),0,0,1);
   float size=jet?1.f:.32f;
   glScalef(size,size,size);
   glTranslatef(0,2.35f,0);
   body_finish(s,day,0);
   /* Taper the pressure hull at the nose and tail and sweep each lifting surface. */
   const float stations[][2]={{-16,.13f},{-12,.95f},{-7,1.68f},{9,1.68f},{13,1.35f},{16,.22f}};
   for(int j=0;j<5;j++){
    glBegin(GL_QUAD_STRIP);
    for(int k=0;k<=18;k++){
     float a=k*.349066f;
     float shade=.78f+.12f*cosf(a);
     glColor3f(shade,shade,shade+.04f);
     for(int n=j;n<=j+1;n++)glVertex3f(stations[n][1]*sinf(a),stations[n][1]*cosf(a),stations[n][0]);
    }glEnd();
   }
   for(int side=-1;side<=1;side+=2){
    glColor3f(.72f,.75f,.77f);glBegin(GL_QUADS);
    glVertex3f(0,0,4);glVertex3f(side*15,1,jet?-4:3);glVertex3f(side*15,1,jet?-5.5f:1);glVertex3f(0,0,-3);
    glVertex3f(0,1,-9);glVertex3f(side*5.6f,1.6f,-13);glVertex3f(side*5.6f,1.6f,-14.2f);glVertex3f(0,1,-13);
    glEnd();
    if(jet)market_body(side*5.3f,-.85f,1.2f,.82f,.82f,2.2f,.34f,.39f,.44f);
   }
   glColor3f(.18f,.30f,.47f);glBegin(GL_TRIANGLES);glVertex3f(0,1,-8);glVertex3f(0,6,-14);glVertex3f(0,1,-14);glEnd();
   if((int)p[6]&4){
    for(int wheel=0;wheel<3;wheel++){
     float wx=wheel==0?0.f:wheel==1?-2.f:2.f,wz=wheel==0?9.f:-.6f;
     market_panel(wx,-2.f,wz,.10f,.95f,.12f,.39f,.40f,.41f);
     market_body(wx,-1.98f,wz,.24f,.37f,.37f,.09f,.10f,.11f);
    }
   }
   if(!jet){
    glPushMatrix();glTranslatef(0,0,16.15f);glRotatef(fmodf(age*1640.f,360.f),0,0,1);
    market_panel(0,-3.4f,0,.16f,6.8f,.10f,.15f,.16f,.17f);glPopMatrix();
   }
   market_body(0,.66f,13.3f,.94f,.38f,.63f,.12f,.18f,.24f);
   end_body_finish(s);
   for(int side=-1;side<=1;side+=2){
    market_body(side*15,1,jet?-4.5f:2.f,.17f,.12f,.2f,side<0?1.f:.04f,side>0?1.f:.05f,.05f);
    if((int)p[6]&4)market_body(side*2.8f,.2f,3.6f,.21f,.12f,.2f,1.f,.96f,.83f);
   }
   market_body(0,0,-16.12f,.14f,.14f,.14f,1.f,.95f,.86f);
   if((int)p[6]&1)market_body(0,1.8f,-1,.19f,.16f,.2f,1,.12f,.08f);
  }else if(kind==21){
   /* Match the drivable loading bridge, including its street-end grade. */
   float length=pose,rise=p[6];
   glBegin(GL_QUADS);
   glColor3f(.33f,.36f,.36f);
   glVertex3f(-4.4f,.02f,0);glVertex3f(4.4f,.02f,0);
   glVertex3f(4.4f,rise+.02f,length);glVertex3f(-4.4f,rise+.02f,length);
   for(int side=-1;side<=1;side+=2){
    float x=side*4.1f;
    glColor3f(.92f,.72f,.22f);
    glVertex3f(x-.09f,.035f,0);glVertex3f(x+.09f,.035f,0);
    glVertex3f(x+.09f,rise+.035f,length);glVertex3f(x-.09f,rise+.035f,length);
   }
   glEnd();
  }else if(kind==20){
   body_finish(s,day,0);
   market_body(0,1.25f,0,1.f,.93f,2.f,.80f,.23f,.09f);
   market_body(0,1.42f,.73f,.95f,.75f,1.40f,.13f,.25f,.32f);
   market_body(0,1.45f,-2.75f,.28f,.30f,2.25f,.77f,.23f,.09f);
   market_panel(0,1.91f,-4.75f,.08f,.58f,.30f,.75f,.22f,.10f);
   for(int side=-1;side<=1;side+=2){
    market_panel(side*.86f,.09f,0,.065f,.07f,1.67f,.17f,.19f,.20f);
    for(int end=-1;end<=1;end+=2)
     market_panel(side*.80f,.39f,end*.85f,.055f,.30f,.055f,.24f,.26f,.27f);
   }
   market_panel(0,2.28f,0,.08f,.30f,.08f,.22f,.24f,.24f);
   glPushMatrix();glRotatef(pose,0,1,0);
   market_panel(0,2.60f,0,4.9f,.035f,.14f,.18f,.19f,.20f);
   market_panel(0,2.60f,0,.14f,.035f,4.9f,.18f,.19f,.20f);glPopMatrix();
   glPushMatrix();glTranslatef(.15f,1.9f,-4.72f);glRotatef(pose*2,1,0,0);
   market_panel(0,0,0,.035f,.72f,.075f,.19f,.20f,.21f);glPopMatrix();
   end_body_finish(s);
   if(p[6]>=0)flight_lights(1,p[7]>0,age,day);
  }else if(kind==26 || kind==27){
   market_panel(0,-.05f,0,.048f,2.52f,.042f,.39f,.40f,.40f);
   market_panel(0,2.24f,0,.24f,.46f,.10f,.12f,.13f,.13f);
   if(kind==26 && pose!=2.f){
    static const char *walk[]={"0001100","0001100","0011000","0111100","1010010","0011000","0100100","1000010"};
    static const char *hand[]={"0010100","0110110","0111110","0111110","1111110","0111110","0011100","0011100"};
    const char **icon=pose==1.f?walk:hand;
    for(int r=0;r<8;r++)for(int c=0;c<7;c++)if(icon[r][c]=='1')
     market_panel((c-3)*.043f,2.46f+(3.f-r)*.043f,.112f,.021f,.021f,.003f,
                  1.f,pose==1.f?.98f:.38f,pose==1.f?.90f:.035f);
   }else if(kind==27){
    glPushMatrix();glTranslatef(0,2.84f,0);glRotatef(45,0,0,1);
    market_panel(0,0,0,.22f,.22f,.025f,.95f,.76f,.07f);glPopMatrix();
    for(int side=-1;side<=1;side+=2)
     market_panel(side*.12f,2.46f,.112f,.077f,.053f,.01f,pose>.5f?1.f:.28f,pose>.5f?.58f:.19f,.025f);
   }
  }else if(kind==69){
   /* Yellow diamond facing approaching traffic. Left lane ends, or a
    * branch joins the through lane from the indicated side. */
   market_panel(0,1.4f,0,.045f,1.4f,.045f,.46f,.47f,.47f);
   glPushMatrix();glTranslatef(0,2.6f,-.05f);
   glPushMatrix();glRotatef(45,0,0,1);
   market_panel(0,0,0,.53f,.53f,.035f,.14f,.14f,.12f);
   market_panel(0,0,-.038f,.50f,.50f,.009f,.99f,.78f,.04f);
   glPopMatrix();
   if(pose==0.f){
    market_panel(.20f,0,-.057f,.030f,.37f,.009f,.06f,.06f,.05f);
    market_panel(-.20f,-.20f,-.057f,.030f,.17f,.009f,.06f,.06f,.05f);
    glPushMatrix();glTranslatef(-.10f,.12f,-.057f);glRotatef(-33,0,0,1);
    market_panel(0,0,0,.030f,.20f,.009f,.06f,.06f,.05f);glPopMatrix();
   }else{
    market_panel(0,0,-.057f,.045f,.32f,.009f,.06f,.06f,.05f);
    glBegin(GL_TRIANGLES);glColor3f(.06f,.06f,.05f);
    glVertex3f(-.12f,.23f,-.068f);glVertex3f(0,.42f,-.068f);glVertex3f(.12f,.23f,-.068f);glEnd();
    glPushMatrix();glTranslatef(.12f*pose,-.06f,-.057f);glRotatef(40.f*pose,0,0,1);
    market_panel(0,0,0,.043f,.21f,.009f,.06f,.06f,.05f);glPopMatrix();
   }
   glPopMatrix();
  }else if(kind==68){
   /* Free-roaming winter gear follows the sampled grade under the rider. */
   glRotatef(-p[6],1,0,0);
   if((int)pose==3){
    /* Twin-tip board with raised nose and tail, sidecut and crossed bindings. */
    glBegin(GL_TRIANGLE_STRIP);
    for(int j=-16;j<=16;j++){
     float t=j/16.f,tip=fmaxf(0.f,(fabsf(t)-.81f)/.19f);
     float w=(.133f+.028f*t*t)*sqrtf(fmaxf(0.f,1.f-tip*tip));
     glColor3f(.08f+.83f*tip,.47f,.52f-.4f*tip);
     glVertex3f(-w,.088f*tip*tip,.83f*t);
     glVertex3f(w,.088f*tip*tip,.83f*t);
    }
    glEnd();
    for(int side=-1;side<=1;side+=2){
     glPushMatrix();glTranslatef(0,.025f,.20f*side);glRotatef(14.f*side,0,1,0);
     market_panel(0,0,0,.14f,.022f,.068f,.10f,.12f,.15f);
     market_panel(-.1f,.06f,0,.02f,.06f,.065f,.88f,.32f,.1f);
     glPopMatrix();
    }
   }else if((int)pose==2){
    for(int side=-1;side<=1;side+=2){
     market_panel(.23f*side,0,0,.025f,.14f,.77f,.30f,.32f,.33f);
     market_panel(.23f*side,.13f,0,.035f,.045f,.80f,.46f,.24f,.10f);
    }
    for(int j=-2;j<=2;j++)
     market_panel(0,.17f,j*.25f,.30f,.045f,.105f,.75f,.43f,.18f);
   }else{
    for(int side=-1;side<=1;side+=2){
     glPushMatrix();
     glTranslatef(side*.14f,0,(int)pose==0?side*p[7]:0);
     if((int)pose==0){
      glBegin(GL_TRIANGLE_FAN);glColor3f(.17f,.29f,.32f);glVertex3f(0,.03f,0);
      for(int j=0;j<=16;j++){
       float angle=j*.3926991f;
       glVertex3f(.12f*cosf(angle),.03f,.36f*sinf(angle));
      }
      glEnd();
      market_panel(0,.035f,.035f,.092f,.028f,.045f,.84f,.34f,.09f);
     }else{
      market_panel(0,0,0,.055f,.026f,.79f,.12f,.50f,.62f);
      glTranslatef(0,0,.79f);glRotatef(-18,1,0,0);
      market_panel(0,0,.10f,.054f,.026f,.10f,.91f,.47f,.09f);
     }
     glPopMatrix();
    }
   }
  }else if(kind==67){
   const float vest[]={.80f,.90f,.12f};
   float hands[2][3]={{0}};
   market_person_draw(&s->people[0],0,pose>=2.f?pose-2.f:12.f,vest,0.f,0,hands,NULL,NULL,0);
   market_panel(0,1.73f,0,.105f,.035f,.11f,.08f,.12f,.18f);
   market_panel(0,1.70f,.08f,.10f,.012f,.08f,.08f,.12f,.18f);
   glPushMatrix();
   glTranslatef(hands[0][0],hands[0][1],hands[0][2]);
   glRotatef(pose==1.f?50.f+22.f*sinf(age*3.f):10.f,0,0,1);
   market_panel(0,.16f,0,.025f,.16f,.025f,1.f,.39f,.05f);
   glPopMatrix();
  }else if(kind==65){
   market_panel(0,.035f,0,.21f,.035f,.21f,.13f,.13f,.13f);
   const float heights[]={.06f,.30f,.40f,.64f},radii[]={.16f,.105f,.082f,.027f};
   for(int band=0;band<3;band++){
    if(band==1)glColor3f(.96f,.96f,.90f);else glColor3f(.99f,.30f,.035f);
    glBegin(GL_QUAD_STRIP);
    for(int k=0;k<=10;k++){
     float a=k*.6283185f;
     for(int j=band;j<=band+1;j++)glVertex3f(radii[j]*cosf(a),heights[j],radii[j]*sinf(a));
    }
    glEnd();
   }
  }else if(kind==66){
   market_panel(0,.045f,0,.045f,.045f,.13f,.73f,.065f,.025f);
   glPushAttrib(GL_ENABLE_BIT|GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
   glDisable(GL_LIGHTING);glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE);glDepthMask(GL_FALSE);
   float pulse=.8f+.2f*sinf(age*13.f+p[1]);
   glBegin(GL_TRIANGLE_FAN);glColor4f(1,.27f,.025f,pulse);glVertex3f(0,.055f,0);
   for(int k=0;k<=12;k++){float a=k*.5235988f;
    glColor4f(1,.10f,.01f,0);glVertex3f(.65f*cosf(a),.055f,.65f*sinf(a));}
   glEnd();glPopAttrib();
   market_panel(0,.105f,-.10f,.045f,.085f*pulse,.045f,1.f,.72f,.18f);
  }else if(kind==16 || kind==63 || kind==64){
   /* The mast extends along local X from the curb into the approach. A
    * portal meter hangs directly from the tunnel lintel. */
   float reach=p[6],bottom=kind==64?4.12f:5.15f;
   if(kind==64){
    market_panel(0,4.86f,-.12f,.06f,.38f,.08f,.38f,.40f,.39f);
   }else{
    market_panel(0,-.05f,0,.10f,6.03f,.10f,.38f,.40f,.39f);
    market_panel(reach*.5f,5.88f,0,fabsf(reach)*.5f+.09f,.15f,.09f,.48f,.50f,.48f);
   }
   glTranslatef(reach,bottom,-.15f);
   for(int face=0;face<(kind==16?4:1);face++){
    int lamp=face%2?(int)pose/3:(int)pose%3;
    market_panel(0,0,-.12f,.19f,.78f,.10f,.12f,.13f,.13f);
    market_panel(0,.51f,-.235f,.105f,.18f,.02f,lamp==2?.98f:.16f,.045f,.025f);
    if(kind==16)market_panel(0,.30f,-.235f,.105f,.18f,.02f,lamp==1?1.f:.15f,lamp==1?.61f:.09f,.025f);
    market_panel(0,.09f,-.235f,.105f,.18f,.02f,.03f,lamp==0?.94f:.13f,.07f);
    glRotatef(90.f,0,1,0);
   }
  }else if(kind==57){
   market_panel(0,.10f,0,.085f,.035f,.40f,.18f,.48f,.40f);
   rolling_wheel(0,.11f,-.40f,.043f,travel);
   steer_about(fork,.37f);
   market_panel(0,.59f,.37f,.023f,.49f,.023f,.48f,.52f,.50f);
   market_panel(0,1.08f,.37f,.19f,.025f,.026f,.13f,.15f,.14f);
   rolling_wheel(0,.11f,.40f,.043f,travel);
  }else if(kind==13){
   trail_bike(fork,active?s->pedal_phase*6.2831853f:0.f,travel);
  }else if(kind==9 && s->vehicle_mesh[6]){
   hinged_vehicle(s,6,3,2,door,travel);
   market_panel(-.29f,1.60f,-.12f,.26f,.055f,.11f,pose>=0 && pose<.5f?1.f:.30f,.04f,.04f);
   market_panel(.29f,1.60f,-.12f,.26f,.055f,.11f,.04f,.10f,pose>=.5f?1.f:.30f);
  }else if(kind==9){
   static const float liveries[][3]={{.10f,.13f,.16f},{.21f,.38f,.50f},{.68f,.63f,.52f},{.30f,.30f,.31f},{.47f,.12f,.17f}};
   const float *paint=liveries[(unsigned)p[6]%5];
   market_panel(0,.33f,0,.92f,.49f,2.26f,paint[0],paint[1],paint[2]);
   market_body(0,.91f,-.10f,.87f,.55f,1.42f,.32f,.39f,.43f);
   for(int side=-1;side<=1;side+=2){
    market_panel(side*.92f,.51f,0,.02f,.25f,.93f,.84f,.85f,.81f);
    for(int axle=-1;axle<=1;axle+=2)
     rolling_wheel(side*.87f,.35f,axle*1.42f,.14f,travel);
   }
   market_panel(-.25f,1.46f,0,.23f,.07f,.11f,pose>=0 && pose<.5f?1.f:.30f,.08f,.09f);
   market_panel(.25f,1.46f,0,.23f,.07f,.11f,.09f,.16f,pose>=.5f?1.f:.32f);
  }else if(kind==8){
   glUseProgram(s->fleet_program);
   if(s->fleet_program)glUniform1i(s->fleet_finish,-1);
   glPushAttrib(GL_ENABLE_BIT|GL_DEPTH_BUFFER_BIT);
   glDisable(GL_CULL_FACE);glDisable(GL_BLEND);glEnable(GL_DEPTH_TEST);glDepthMask(GL_TRUE);
   if((int)p[6]==4)passenger_catamaran();else docked_ferry((int)p[6],pose);
   glPopAttrib();
   glUseProgram(0);
  }else if(kind==74){
   practice_hoop(pose,p[6],day);
  }else if(kind==77){
   int tool=(int)p[6];
   if(tool<=2){
    /* Canvas delivery satchel and folded editions. */
    market_panel(.26f,.73f,0,.105f,.31f,.18f,.13f,.25f,.41f);
    market_panel(.26f,.93f,0,.112f,.03f,.186f,.90f,.56f,.11f);
    for(int i=-1;i<=1;i++){
     market_panel(.26f,1.f,.09f*i,.08f,.10f,.033f,.86f,.85f,.79f);
     if(tool==1)market_panel(.26f,1.055f,.09f*i,.081f,.021f,.034f,.13f,.21f,.32f);
    }
   }else if(tool==5){
    /* Tilt a galvanized watering can and pour only at the bottom of the stroke. */
    float pour=.5f+.5f*sinf(age*1.85f);
    glPushMatrix();glTranslatef(.14f,.93f,.40f);
    glRotatef(6.f+29.f*pour,1,0,0);
    market_body(0,-.125f,0,.123f,.133f,.146f,.20f,.50f,.50f);
    for(int j=-1;j<=1;j++)market_panel(0,-.09f,j*.095f,.013f,.15f,.014f,.30f,.56f,.55f);
    market_panel(0,.06f,0,.014f,.023f,.102f,.32f,.57f,.55f);
    glRotatef(-20.f,1,0,0);
    market_panel(0,-.16f,.24f,.019f,.04f,.18f,.23f,.45f,.47f);
    market_body(0,-.14f,.42f,.042f,.042f,.025f,.62f,.68f,.64f);
    if(pour>.62f){
     glTranslatef(0,-.14f,.42f);glRotatef(14.f-29.f*pour,1,0,0);
     for(int i=0;i<9;i++){
      float t=fmodf(age*2.1f+i*.17f,1.f);
      market_body(.02f*sinf(i),-.30f*t*t,.16f*t,.007f,.017f,.008f,.55f,.84f,1.f);
     }
    }
    glPopMatrix();
   }else{
    glPushMatrix();glTranslatef(.27f,.97f,.18f);
    glRotatef(-34.f-18.f*sinf(pose*3.14159f),1,0,0);
    market_panel(0,-1.f,0,.021f,1.2f,.021f,.57f,.36f,.15f);
    float width=tool==3?.26f:.078f;
    market_panel(0,-1.18f,0,width,.32f,.028f,.20f,.34f,.43f);
    market_panel(0,-1.19f,0,width,.04f,.05f,.67f,.71f,.74f);
    glPopMatrix();
   }
  }else if(kind==78){
   market_body(0,0,0,.24f,.11f,.25f,.90f,.89f,.82f);
   for(int i=-1;i<=1;i+=2)for(int j=-1;j<=1;j+=2){
    glPushMatrix();glRotatef(i*(j>0?45.f:135.f),0,1,0);
    market_panel(0,-.02f,.23f,.035f,.051f,.24f,.15f,.20f,.23f);
    glTranslatef(0,.01f,.45f);
    market_body(0,.03f,0,.06f,.06f,.06f,j>0?.22f:.94f,j>0?.76f:.13f,.09f);
    glRotatef(pose*1560*i*j,0,1,0);
    market_panel(0,.09f,0,.20f,.014f,.022f,.14f,.18f,.20f);
    glPopMatrix();
   }
   if(p[6]){
    market_panel(0,-.31f,0,.16f,.23f,.14f,.62f,.41f,.25f);
    market_panel(0,-.312f,0,.031f,.233f,.141f,.87f,.71f,.47f);
   }
  }else if(kind==80){
   /* Temporary storm scene. A hanging service loop and two portable barriers. */
   float last_x=0.f,last_y=4.f;
   for(int k=1;k<=12;k++){
    float t=k/12.f,x=2.8f*t,y=.09f+3.91f*(1.f-t)*(1.f-t)*(1.f-t);
    float dx=x-last_x,dy=y-last_y;
    glPushMatrix();glTranslatef((last_x+x)*.5f,(last_y+y)*.5f,0);
    glRotatef(57.29578f*atan2f(dy,dx),0,0,1);
    market_panel(0,0,0,hypotf(dx,dy)*.51f,.036f,.036f,.08f,.09f,.09f);
    glPopMatrix();last_x=x;last_y=y;
   }
   for(int i=-1;i<=1;i+=2){
    glPushMatrix();glTranslatef(1.45f,0,i*.92f);
    body_finish(s,day,0);
    for(int j=-1;j<=1;j+=2){
     market_panel(j*.86f,.02f,0,.12f,.05f,.31f,.14f,.16f,.17f);
     market_panel(j*.86f,.06f,0,.049f,.92f,.05f,.90f,.88f,.81f);
    }
    market_panel(0,.64f,0,1.03f,.24f,.07f,.98f,.95f,.83f);
    for(int j=-3;j<=3;j++){
     glPushMatrix();glTranslatef(.295f*j,.76f,0);glRotatef(-26.f,0,0,1);
     market_panel(0,-.127f,0,.061f,.254f,.073f,1.f,.31f,.035f);
     glPopMatrix();
    }
    end_body_finish(s);
    market_panel(.86f,.98f,0,.08f,.16f,.08f,pose<.5f?1.f:.5f,pose<.5f?.63f:.2f,.03f);
    glPopMatrix();
   }
  }else if(kind==79){
   for(int i=-1;i<=1;i+=2){
    market_panel(i*.74f,0,0,.22f,.07f,1.86f,.12f,.16f,.19f);
    market_panel(i*.74f,.05f,0,.075f,pose,.93f,.36f,.41f,.43f);
    market_panel(i*.74f,pose+.05f,0,.24f,.09f,1.92f,.88f,.50f,.09f);
   }
   glTranslatef(0,pose+.14f,0);
   if(s->vehicle_mesh[10])hinged_vehicle(s,10,(unsigned)p[6],0,0,0);
   else street_vehicle(s,day,0,(unsigned)p[6],0,0);
  }else if(kind==76){
   /* Small two-sided open/closed light below the checkout number. */
   market_panel(0,0,0,.48f,.05f,.06f,pose?.13f:.94f,pose?.91f:.13f,.12f);
  }else if(kind==75){
   practice_ball(s,p,eye_x,eye_y,eye_z,day,sun_angle,weather);
  }else if(kind==73){
   if(pose==38)postal_carton(0,0,0);
   else if(pose==39){
    for(int k=-1;k<=1;k+=2)for(int j=-1;j<=1;j+=2)
     rolling_wheel(.34f*k,.064f,.205f*j,.035f,0);
    market_panel(0,.115f,0,.43f,.055f,.265f,.24f,.28f,.32f);
    for(int k=-1;k<=1;k+=2){
     market_panel(k*.41f,.16f,0,.02f,.78f,.257f,.33f,.41f,.47f);
     market_panel(0,.17f,k*.245f,.41f,.48f,.018f,.08f,.20f,.37f);
    }
    market_panel(0,.64f,0,.405f,.025f,.235f,.24f,.28f,.33f);
    market_panel(0,.92f,-.23f,.425f,.032f,.022f,.36f,.42f,.48f);
    if(p[6]>0)postal_carton(0,.67f,0);
    if(p[6]>1)postal_carton(0,.934f,0);
   }
   else if(pose>=33 && pose<=37)counter_ticket((int)pose,(int)p[6]);
   else if(pose>=30 && pose<=32)curb_cart(s,day,pose,p[6]);
   else if(pose==28 || pose==29){
    /* Low caster tray and the equipment for the current service ticket. */
    for(int i=-1;i<=1;i+=2)for(int j=-1;j<=1;j+=2)
     rolling_wheel(i*.16f,.048f,j*.21f,.024f,0);
    market_panel(0,.09f,0,.22f,.075f,.29f,.73f,.12f,.05f);
    if(pose==28){
     glPushMatrix();glTranslatef(0,.165f,0);
     rolling_wheel(0,.303f,0,.112f,0);glPopMatrix();
     market_panel(-.17f,.16f,0,.024f,.66f,.024f,.61f,.63f,.65f);
     market_panel(-.17f,.82f,0,.03f,.04f,.17f,.14f,.14f,.16f);
    }else{
     market_body(0,.31f,0,.175f,.21f,.175f,.16f,.21f,.24f);
     market_panel(0,.45f,0,.029f,.42f,.029f,.6f,.63f,.66f);
     market_body(0,.85f,0,.24f,.08f,.24f,.10f,.12f,.14f);
     if((int)p[6]==2)market_panel(0,.89f,0,.008f,.17f,.008f,.14f,.09f,.04f);
     market_panel(0,.17f,.22f,.08f,.21f,.045f,.97f,.65f,.085f);
     market_panel(.04f,.38f,.22f,.027f,.035f,.027f,.72f,.06f,.02f);
    }
   }else if(pose>=20 && pose<=26){
    market_garden((int)pose,(int)p[6],age);
   }else if((int)pose==4){
    market_panel(0,0,0,.29f,.12f,.14f,.08f,.14f,.19f);
    for(int i=-1;i<=1;i+=2){
     market_panel(i*.13f,.12f,0,.022f,.16f,.025f,.69f,.56f,.23f);
     market_body(i*.13f,.31f,0,.10f,.10f,.037f,i>0?.91f:.08f,.22f,i>0?.11f:.92f);
     market_body(i*.13f,.31f,.03f,.077f,.077f,.02f,.94f,.94f,.89f);
     glPushMatrix();glTranslatef(i*.13f,.31f,.05f);glRotatef(43.f*i,0,0,1);
     market_panel(0,0,0,.006f,.065f,.004f,.12f,.14f,.17f);glPopMatrix();
    }
   }else if((int)pose==14){
    market_panel(0,0,0,.44f,.07f,.41f,.33f,.35f,.37f);
    market_panel(0,.07f,0,.39f,.85f,.36f,.64f,.66f,.63f);
    for(int i=0;i<16;i++)
     market_panel(0,.17f+.039f*i,.36f,.33f,.027f,.01f,.16f,.21f,.22f);
    glPushMatrix();glTranslatef(0,.93f,0);
    if((int)p[6]&2)glRotatef(age*430.f,0,1,0);
    for(int i=0;i<3;i++){
     glRotatef(120,0,1,0);market_panel(.16f,0,0,.14f,.02f,.072f,.13f,.16f,.16f);
    }
    glPopMatrix();
    for(int i=-4;i<=4;i++)market_panel(.072f*i,.96f,0,.008f,.012f,.32f,.41f,.45f,.45f);
   }else if((int)pose==5){
    for(int i=0;i<24;i++){
     glPushMatrix();glTranslatef(0,.33f,0);glRotatef(i*15.f,0,0,1);
     for(int s=-1;s<=1;s+=2)market_panel(0,0,s*.15f,.045f,.32f,.019f,.72f,.48f,.23f);
     market_panel(0,0,0,.04f,.24f,.14f,.09f,.12f,.14f);
     glPopMatrix();
    }
   }else if((int)pose==15){
    market_panel(0,0,0,.035f,.95f,.035f,.13f,.15f,.16f);
    market_panel(0,.75f,0,.16f,.36f,.10f,.69f,.72f,.76f);
    for(int i=-1;i<=1;i++)market_panel(i*.048f,.93f,.105f,.014f,.02f,.008f,.12f,.87f,.53f);
   }else if((int)pose==6 || (int)pose==16){
    float height=pose>10?.96f:.64f;
    for(int i=-1;i<=1;i+=2)market_panel(i*.54f,0,0,.046f,height,.055f,.56f,.29f,.14f);
    if(pose>10)for(int j=-4;j<=4;j++)market_panel(j*.109f,.08f,0,.018f,.87f,.018f,.27f,.16f,.09f);
    market_panel(0,height,0,.64f,.065f,.093f,.83f,.55f,.29f);
    market_panel(0,.08f,0,.56f,.05f,.045f,.65f,.39f,.18f);
   }else if((int)pose==27){
    /* Painted casing sits outside the clear door opening. */
    for(int i=-1;i<=1;i+=2)market_panel(.72f*i,0,0,.06f,2.18f,.052f,.12f,.34f,.38f);
    if(p[6]>=2)market_panel(0,2.18f,0,.82f,.135f,.07f,.12f,.34f,.38f);
   }else if((int)pose==7){
    market_panel(0,0,0,.23f,.09f,.3f,.17f,.19f,.23f);
    market_panel(0,.09f,0,.20f,.01f,.27f,.36f,.65f,.76f);
    market_panel(.15f,.12f,0,.019f,.34f,.018f,.82f,.69f,.25f);
    market_body(0,.46f,0,.17f,.049f,.049f,.87f,.88f,.84f);
   }else if((int)pose==8){
    market_panel(0,.13f,0,.22f,.38f,.19f,.92f,.62f,.06f);
    for(int s=-1;s<=1;s+=2){
     market_body(.23f*s,.13f,0,.056f,.14f,.14f,.095f,.108f,.12f);
     market_panel(.14f*s,.5f,0,.018f,.35f,.018f,.17f,.18f,.2f);
    }
    market_panel(0,.85f,0,.16f,.044f,.02f,.16f,.18f,.18f);
   }else if((int)pose==18){
    if((int)p[6]&4)for(int i=0;i<25;i++){
     float t=fmodf(age*3.f+i*.161f,1.f);
     market_body((i%5-2)*.105f*t,.52f*(1-t),.57f*t,.017f,.028f,.031f,.68f,.88f,.98f);
    }
   }else if((int)pose==12){
    /* Folded top on the merchant's counter, collar and swing tag. */
    int garment=(int)p[6];
    float thick=garment==1?.085f:.042f;
    market_panel(0,0,0,.17f,thick,.20f,garment==0?.63f:.13f,.26f,garment==2?.51f:.14f);
    market_panel(0,thick,.14f,.062f,.013f,.042f,.08f,.14f,.18f);
    market_panel(.09f,thick,.055f,.03f,.006f,.05f,.93f,.87f,.69f);
   }else if((int)pose==9){
    gutter_leaves((unsigned)p[6],day,pose-9.5f);
   }else if((int)pose==1){
    market_body(0,.135f,0,.215f,.201f,.19f,.10f,.12f,.13f);
    market_body(.02f,.344f,0,.062f,.06f,.066f,.16f,.19f,.21f);
   }else if((int)pose==2){
    for(int i=-1;i<=1;i++){
     market_panel(.02f*i,i*.044f+.046f,0,.183f,.043f,.135f,.63f,.46f,.28f);
     market_panel(.08f,i*.044f+.046f,0,.018f,.045f,.138f,.84f,.69f,.47f);
    }
   }else if((int)pose==3){
    for(int i=0;i<5;i++){
     float u=.27f*cosf(2.51f*i),z=.15f*sinf(2.51f*i),h=.17f+.042f*i;
     market_panel(u,0,z,.009f,h,.009f,.26f,.44f,.12f);
     for(int j=0;j<5;j++)
      market_body(u+.043f*cosf(1.257f*j),h,z+.043f*sinf(1.257f*j),.044f,.027f,.044f,.98f,.26f+.1f*i,.32f);
     market_body(u,h+.02f,z,.03f,.026f,.03f,.94f,.76f,.19f);
    }
   }else{
    market_panel(0,0,0,.225f,.294f,.155f,.67f,.46f,.27f);
    market_panel(0,0,0,.03f,.298f,.158f,.85f,.66f,.39f);
    market_panel(.12f,.297f,0,.061f,.004f,.09f,.94f,.91f,.83f);
    for(int i=0;i<4;i++)market_panel(.12f,.302f,.022f*i,.046f,.002f,.004f,.19f,.20f,.21f);
   }
  }else if(kind==72){
   /* Cooked dish on the kitchen counter, one setting per serving. */
   int dish=(int)pose;
   for(int j=0;j<(int)p[6] && j<2;j++){
    float u=.42f*j;
    market_body(u,.016f,0,.195f,.02f,.195f,.94f,.92f,.82f);
    if(dish==1 || dish==4 || dish==7 || dish==11){
     market_body(u,.074f,0,.137f,.069f,.137f,.23f,.47f,.45f);
     market_body(u,.132f,0,.104f,.014f,.104f,dish==7?.29f:.78f,dish==11?.31f:.70f,.37f);
    }else if(dish==0 || dish==3){
     market_body(u,.055f,0,.153f,.038f,.062f,.95f,.44f,.27f);
     for(int k=-1;k<=1;k++)market_body(u+.049f*k,.056f,.088f,.024f,.02f,.038f,.29f,.54f,.17f);
    }else{
     market_panel(u,.03f,0,.122f,.036f,.111f,.83f,.57f,.22f);
     market_panel(u,.066f,0,.113f,.021f,.105f,.58f,.26f,.15f);
     for(int k=-1;k<=1;k++)market_body(u+.062f*k,.102f,0,.027f,.024f,.041f,.89f,.27f,.17f);
    }
   }
  }else if(kind==70 && pose>=1.f){
   /* Smaller carry modes use the same unpaid load as the cart. */
   if(pose<2.f){
    market_panel(0,.59f,0,.145f,.025f,.206f,.10f,.27f,.24f);
    for(int i=-1;i<=1;i+=2){
     market_panel(i*.14f,.59f,0,.012f,.16f,.21f,.09f,.42f,.32f);
     market_panel(0,.59f,i*.20f,.14f,.16f,.012f,.09f,.42f,.32f);
     market_panel(i*.14f,.74f,0,.01f,.135f,.012f,.12f,.16f,.19f);
    }
    market_panel(0,.86f,0,.15f,.016f,.015f,.12f,.16f,.19f);
   }else for(int j=0;j<2 && j<(int)p[6];j++)market_carry_hand(s->cart_seed,j?1.f:-1.f);
   if(p[6]>0.f)market_cart_load(s);
  }else if(kind==70){
   /* Leave the load visible over a low wire gate. Cant the handle
      toward the shopper so it clears the view into the basket. */
   for(int i=-1;i<=1;i+=2){
    float u=.225f*i;
    for(int j=-1;j<=1;j+=2){
     market_body(u,.065f,j*.27f,.039f,.069f,.069f,.10f,.13f,.15f);
     market_panel(u,.12f,j*.27f,.012f,.46f,.012f,.49f,.54f,.56f);
    }
    market_panel(u,.16f,0,.013f,.026f,.28f,.39f,.44f,.46f);
    glColor3f(.54f,.60f,.62f);
    bike_tube(u,.56f,-.32f,.935f,-.515f,.012f);
    market_panel(u,.55f,0,.011f,.021f,.34f,.37f,.43f,.45f);
    market_panel(u,.828f,0,.009f,.016f,.34f,.61f,.67f,.71f);
    market_panel(0,.828f,.33f*i,.226f,.016f,.009f,.61f,.67f,.71f);
    for(int j=0;j<4;j++){
     float h=.59f+j*.063f;
     market_panel(u,h,0,.003f,.006f,.33f,.54f,.59f,.63f);
     market_panel(0,h,i*.33f,.226f,.006f,.003f,.54f,.59f,.63f);
     market_panel((j+.5f)*i*.055f,.57f,.33f,.003f,.26f,.003f,.51f,.54f,.56f);
    }
    for(int j=-5;j<=5;j++)market_panel(u,.57f,.065f*j,.003f,.26f,.003f,.51f,.54f,.56f);
   }
   glPushMatrix();glTranslatef(0,.935f,-.515f);glRotatef(90.f,0,0,1);
   glColor3f(.06f,.33f,.28f);bike_tube(0,-.25f,0,.25f,0,.021f);
   for(int i=-1;i<=1;i+=2)market_body(0,.25f*i,0,.022f,.016f,.022f,.05f,.21f,.19f);
   glPopMatrix();
   market_panel(0,.55f,0,.23f,.02f,.33f,.28f,.32f,.35f);
   if(p[6]>0.f)market_cart_load(s);
  }else if(kind==71){
   if((int)p[6]==3){
    market_panel(0,0,0,.38f,.64f,.20f,.29f,.17f,.10f);
    market_panel(0,.64f,0,.38f,.36f,.20f,.14f,.49f,.58f);
    market_panel(0,1.f,0,.402f,.034f,.22f,.13f,.19f,.21f);
    float swim=.19f*sinf(pose);
    market_body(swim,.81f,.2f,.103f,.054f,.033f,1.f,.43f,.13f);
    market_body(swim+.10f,.81f,.2f,.032f,.06f,.02f,.87f,.26f,.08f);
    market_body(swim-.045f,.83f,.23f,.012f,.012f,.012f,.05f,.04f,.06f);
   }else if((int)p[6]==4){
    market_body(0,.10f,0,.12f,.10f,.165f,.51f,.25f,.12f);
    market_body(0,.124f,.093f,.09f,.079f,.105f,.93f,.79f,.59f);
    for(int side=-1;side<=1;side+=2){
     market_body(.065f*side,.194f,.094f,.031f,.027f,.012f,.45f,.25f,.16f);
     market_body(.055f*side,.15f,.17f,.014f,.016f,.016f,.08f,.08f,.08f);
    }
   }else if((int)p[6]==1)plaza_dog(pose);
   else{
    market_body(0,.22f,0,.102f,.113f,.21f,.72f,.38f,.16f);
    market_body(0,.327f,.187f,.108f,.11f,.106f,.83f,.48f,.21f);
    market_body(0,.294f,.264f,.068f,.049f,.046f,.97f,.89f,.73f);
    for(int side=-1;side<=1;side+=2){
     market_body(side*.067f,.412f,.16f,.035f,.071f,.03f,.71f,.31f,.15f);
     market_body(side*.048f,.345f,.277f,.014f,.018f,.012f,.12f,.20f,.09f);
     for(int end=-1;end<=1;end++)
      if(end)market_body(side*.058f,.105f,end*.13f+.038f*side*end*sinf(pose),.03f,.109f,.036f,.94f,.82f,.62f);
    }
    for(int i=0;i<8;i++)market_body(.07f*sinf(.4f*i+pose*.26f),.23f+.047f*i,-.19f-.018f*i,
     .03f,.047f,.033f,.56f+.2f*(i%2),.29f,.13f);
   }
  }else if(kind==7){
   if(i && (int)actors[9*(i-1)]==0){
    float yaw=p[4]*.017453293f,dx=leash_hand[0]-p[1],dz=leash_hand[2]-p[3];
    float ex=dx*cosf(yaw)-dz*sinf(yaw),ez=dx*sinf(yaw)+dz*cosf(yaw);
    glColor3f(.25f,.17f,.12f);glBegin(GL_LINE_STRIP);
    for(int j=0;j<=12;j++){
     float t=j/12.f;
     glVertex3f(t*ex,.49f+t*(leash_hand[1]-p[2]-.49f)-.13f*sinf(3.14159f*t),.16f+t*(ez-.16f));
    }
    glEnd();
   }
   plaza_dog(pose);
  }else if(kind==6){
   market_body(0,0,0,.12f,.12f,.44f,.86f,.83f,.72f);
  }else if(kind==2){
   glRotatef(55*pose,1,0,0);
   static const float profile[][3]={{-.42f,.023f,.042f},{-.30f,.055f,.088f},
    {-.11f,.105f,.15f},{.15f,.115f,.16f},{.32f,.080f,.105f},{.46f,.016f,.032f}};
   for(int j=0;j<5;j++){
    glBegin(GL_QUAD_STRIP);
    for(int k=0;k<=12;k++){
     float a=k*.5235988f,up=cosf(a);
     float light=.83f-.26f*up;
     glColor3f(light*.82f,light*.93f,light*.92f);
     for(int end=0;end<2;end++){
      const float *ring=profile[j+end];
      glVertex3f(ring[1]*sinf(a),ring[2]*up,ring[0]);
     }
    }
    glEnd();
   }
   glColor3f(.32f,.39f,.38f);glBegin(GL_TRIANGLES);
   glVertex3f(0,0,-.40f);glVertex3f(0,.17f,-.61f);glVertex3f(0,0,-.55f);
   glVertex3f(0,0,-.40f);glVertex3f(0,0,-.55f);glVertex3f(0,-.14f,-.61f);
   glVertex3f(0,.13f,.08f);glVertex3f(0,.25f,-.12f);glVertex3f(0,.12f,-.18f);
   glEnd();
  }else{
   int gull=kind==3;float scale=gull?1.f:.70f;
   glScalef(scale,scale,scale);
   market_body(0,0,0,.11f,.105f,.29f,gull?.85f:.35f,gull?.86f:.36f,gull?.83f:.39f);
   market_body(0,.095f-(gull?0:.07f*pose),.20f,.078f,.082f,.086f,gull?.91f:.26f,gull?.92f:.34f,gull?.86f:.34f);
   if(gull)for(int side=-1;side<=1;side+=2){
    glPushMatrix();glRotatef(side*31*pose,0,0,1);glBegin(GL_TRIANGLES);
    glColor3f(.73f,.76f,.75f);glVertex3f(0,.08f,.13f);glVertex3f(side*.50f,.15f,.08f);glVertex3f(0,.02f,-.23f);
    glColor3f(.37f,.40f,.42f);glVertex3f(side*.50f,.15f,.08f);glVertex3f(side*.72f,.12f,-.18f);glVertex3f(0,.02f,-.23f);
    glEnd();glPopMatrix();
   }
  }
  glPopMatrix();
 }
 draw_traffic_batch(s,&batch);
 traffic_lights(s,lit_cars,lit_count,eye_x,eye_y,eye_z,focal_pixels,day,haze);
}
