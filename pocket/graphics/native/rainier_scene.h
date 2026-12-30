#include <limits.h>
/* Static world-space terrain and vegetation. Use the SDL OpenGL canvas
 * directly, preserving the renderer state used by subsequent UI drawing. */
void pocket_scene_room_lights(void *ptr,const float *frame,const float *blocks,unsigned count){
 struct gpu_scene *s=ptr;
 if(!s)return;
 if(frame)memcpy(s->room_frame,frame,sizeof(s->room_frame));
 else s->room_frame[3]=0;
 s->room_count=blocks?(count>12?12:count):0;
 if(s->room_count)memcpy(s->room_blocks,blocks,s->room_count*sizeof(s->room_blocks[0]));
}
/* One byte per 2 m cell, shared with service_grid.Circuit. Upload once per fault. */
void pocket_scene_circuit(void *ptr,const unsigned char *cells,size_t bytes){
 struct gpu_scene *s=ptr;
 if(!s || !cells || !bytes || bytes%(256*256) || bytes>8*256*256)return;
 glPushAttrib(GL_TEXTURE_BIT);glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);
 glActiveTexture(GL_TEXTURE8);
 if(!s->circuit)glGenTextures(1,&s->circuit);
 glBindTexture(GL_TEXTURE_2D,s->circuit);
 glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
 glPixelStorei(GL_UNPACK_ROW_LENGTH,0);glPixelStorei(GL_UNPACK_ALIGNMENT,1);
 glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);glPixelStorei(GL_UNPACK_SKIP_ROWS,0);
 glTexImage2D(GL_TEXTURE_2D,0,GL_LUMINANCE8,256,(GLsizei)(bytes/256),0,GL_LUMINANCE,GL_UNSIGNED_BYTE,cells);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
 glPopClientAttrib();glPopAttrib();
}
void pocket_scene_faults(void *ptr,const float *offsets,unsigned count){
 struct gpu_scene *s=ptr;
 if(!s)return;
 s->fault_count=offsets && count<=8?count:0;
 if(s->fault_count)memcpy(s->faults,offsets,s->fault_count*sizeof(s->faults[0]));
}
void pocket_scene_street_lamps(void *ptr,const float *sources,unsigned count){
 struct gpu_scene *s=ptr;
 if(!s)return;
 s->street_lamp_count=count>8?8:count;
 if(s->street_lamp_count)memcpy(s->street_lamps,sources,s->street_lamp_count*sizeof(s->street_lamps[0]));
}
void pocket_scene_headlamps(void *ptr,const float *sources,unsigned count){
 struct gpu_scene *s=ptr;
 s->headlamp_count=count>4?4:count;
 if(s->headlamp_count)memcpy(s->headlamps,sources,s->headlamp_count*sizeof(s->headlamps[0]));
}

void pocket_scene_winch(void *ptr,const float *ends){
 struct gpu_scene *s=ptr;
 s->winch_visible=ends!=NULL;
 if(ends)memcpy(s->winch_line,ends,sizeof(s->winch_line));
}

void pocket_scene_marine_fog(void *ptr,float amount){
 ((struct gpu_scene *)ptr)->marine_fog=amount;
}

/* Avoid specializing the entire terrain program for the first blended
 * light draw, including when lights first become visible in a mirror.
 * The transparent tail already separates lights from glass at upload. */
#define CITY_POWER_AND_FADE \
  "bool unpowered(){for(int i=0;i<8;i++){if(i>=faultCount)break;" \
  "vec2 cell=(relativePos.xz-faults[i])/512.+.5;" \
  "if(all(greaterThanEqual(cell,vec2(0.))) && all(lessThan(cell,vec2(1.)))" \
  " && texture2D(circuit,vec2(cell.x,(cell.y+float(i))/float(faultCount))).r>.5)return true;}return false;}" \
  CITY_FADE_MAIN
/* Streaming may replace a silhouette with its first full facade. Use the
 * incoming surface immediately at street level, even if a dissolve began
 * several blocks away. Keep glass, opaque walls and lights complementary. */
#define CITY_FADE_MAIN \
  "uniform vec2 cityOrigin;void main(){if(cityFade!=0.){float rank=fract(52.982*fract(dot(floor(gl_FragCoord.xy)+cityOrigin,vec2(.06711056,.00583715))));" \
  "float farWeight=smoothstep(160.*160.,400.*400.,dot(relativePos,relativePos));" \
  "float coverage=mix(1.,abs(cityFade),farWeight);" \
  "if(cityFade>0.?rank>=coverage:rank<coverage)discard;}"

static GLuint city_light_program(void){
 const char *vs="#version 120\n"
  "uniform vec3 waterEye;uniform vec2 lightPixel;"
  "varying vec3 relativePos;varying vec4 tint;varying float distanceToEye,haloScale;"
  "void main(){relativePos=gl_Vertex.xyz-waterEye;tint=gl_Color;"
  "vec4 eye=vec4(mat3(gl_ModelViewMatrix)*relativePos,1.);"
  "distanceToEye=length(eye.xyz);gl_Position=gl_ProjectionMatrix*eye;"
  // All three corners share the fixture position. Cull only fully faded sprites.
  "if(distanceToEye>4801. || distanceToEye<(tint.b>.7?4.9:169.)){gl_Position=vec4(2.,2.,2.,1.);return;}"
  "float size=mix(4.7,2.9,smoothstep(650.,3100.,distanceToEye));"
  // Resolve the bulb at street level and a wider pool from above.
  "haloScale=1.;if(tint.b>.7){float down=smoothstep(25.,250.,-relativePos.y);"
  "float radius=min(22.,.5*gl_ProjectionMatrix[1][1]*28./(lightPixel.y*max(1.,distanceToEye)));"
  "haloScale=max(1.,mix(2.,radius/size,down));}"
  "tint.rg=max(tint.rg,vec2(0.))*4.-1.;gl_Position.xy+=tint.rg*size*haloScale*lightPixel*gl_Position.w;}";
 const char *fs="#version 120\n"
  "uniform float cityFade,daylight,hazeDensity;uniform int faultCount;uniform vec2 faults[8];uniform sampler2D circuit;"
  "varying vec3 relativePos;varying vec4 tint;varying float distanceToEye,haloScale;"
  CITY_POWER_AND_FADE
  "float r2=dot(tint.rg,tint.rg);if(r2>1. || (tint.b<.99 && unpowered()))discard;"
  "bool fixture=tint.b>.7;float nearFade=fixture?smoothstep(5.,35.,distanceToEye):smoothstep(170.,480.,distanceToEye);"
  "float power=(1.-smoothstep(.13,.66,daylight))*nearFade"
  "*exp(-distanceToEye*hazeDensity)*(1.-smoothstep(2900.,4800.,distanceToEye));"
  "vec3 hue=fixture?(abs(tint.b-.9)<.01?vec3(1.,.52,.15):tint.b<.76?vec3(.81,.91,1.):vec3(1.,.90,.74)):"
  "mix(vec3(1.,.54,.21),vec3(1.,.83,.59),tint.b);"
  "float core=r2*haloScale*haloScale;float glow=exp(-22.*core)+.21*exp(-4.*core);"
  "if(fixture)glow=.48*glow+.24*exp(-2.5*r2)*(1.-r2);"
  "gl_FragColor=vec4(hue,power*glow*(tint.b>.7?1.:.55+tint.b*.50));return;}";
 GLuint vert=wildlife_shader(GL_VERTEX_SHADER,vs);if(!vert)return 0;
 GLuint frag=wildlife_shader(GL_FRAGMENT_SHADER,fs);if(!frag){glDeleteShader(vert);return 0;}
 GLuint program=glCreateProgram();glAttachShader(program,vert);glAttachShader(program,frag);
 glLinkProgram(program);glDeleteShader(frag);glDeleteShader(vert);
 GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);
 if(!ok){SDL_SetError("City light shader link failed");glDeleteProgram(program);return 0;}
 return program;
}

#define REGIONAL_WATER_AND_COVERAGE \
  "bool covers(vec3 area){vec2 d=abs(pos.xz-area.xy);return area.z>0. && max(d.x,d.y)<=area.z;}" \
  "bool hiddenGround(int slot){if(slot==110)return false;if(covers(flightAreas[110]))return true;" \
  "if(slot==109)return false;if(covers(flightAreas[109]))return true;" \
  "if(slot>=0 && slot<25)return false;" \
  "vec2 cell=mod(floor(pos.xz/8192.+.5),5.);if(covers(flightAreas[int(cell.x+5.*cell.y)]))return true;" \
  "for(int i=25;i<28;i++){if(slot==i)return false;if(covers(flightAreas[i]))return true;}" \
  "if(slot>=0)return false;cell=mod(floor(pos.xz/32768.+.5),9.);return covers(flightAreas[28+int(cell.x+9.*cell.y)]);}" \
  "vec2 waterPair(float i){return floor(255.*texture2D(soundWater," \
  "(vec2(mod(i,2048.),floor(i/2048.))+.5)/vec2(2048.,4096.)).ra+.5);}" \
  "float waterCase(vec2 cell){vec2 tile=floor(cell/16.);vec2 id=waterPair(tile.y*1024.+tile.x);" \
  "float n=id.x+256.*id.y;if(n<3.)return n==2.?255.:(n==1.?15.:0.);" \
  "vec2 local=mod(cell,16.);vec2 pair=waterPair(1048576.+n*128.+local.y*8.+floor(local.x*.5));" \
  "return mod(local.x,2.)==0.?pair.x:pair.y;}" \
  "bool insideWater(float code,vec2 uv){" \
  "if(code==0. || code==15.)return code==15.;" \
  "if(code==3. || code==12. || code==5. || code==10. || dot(abs(uv-.5),vec2(1.))>=.5){" \
  "float bit=(uv.x>=.5?2.:1.)*(uv.y>=.5?4.:1.);return mod(floor(code/bit),2.)==1.;}" \
  "return code==7. || code==11. || code==13. || code==14.;}"
#define REGIONAL_HORIZON \
  "vec3 horizon(){return mix(vec3(.095,.13,.20),mix(vec3(.87,.58,.43),vec3(.68,.80,.86),smoothstep(.35,.9,daylight)),daylight);}"

/* Distant base terrain can put tens of thousands of tiny triangles into
 * a narrow strip at the horizon. Keep the city, vehicle and interior
 * material branches out of this program. The same masks own every seam. */
static GLuint distant_ground_program(void){
 const char *vs="#version 120\n"
  "uniform vec3 waterEye;varying vec3 pos,relativePos;varying vec4 tint;"
  "void main(){pos=gl_Vertex.xyz;relativePos=pos-waterEye;tint=gl_Color;"
  "gl_Position=gl_ProjectionMatrix*vec4(mat3(gl_ModelViewMatrix)*relativePos,1.);}";
 const char *fs="#version 120\n"
  "uniform float daylight,hazeDensity,overcast;uniform vec3 sunWorld,roadbedArea,flightAreas[111];"
  "uniform sampler2D soundWater,forestShade;uniform vec2 shadeCenter;"
  "varying vec3 pos,relativePos;varying vec4 tint;"
  REGIONAL_HORIZON
  REGIONAL_WATER_AND_COVERAGE
  "void main(){vec3 n=normalize(cross(dFdx(relativePos),dFdy(relativePos)));"
  "vec3 col=texture2D(forestShade,pos.xz/shadeCenter+.5).rgb*(.93+.28*(tint.g-.30));"
  "if(covers(roadbedArea)||hiddenGround(-1))discard;"
  "vec2 grid=(pos.xz+vec2(65536.,49152.))/8.;"
  "bool water=tint.a<.2001;if(water)col=tint.rgb;"
  "if(all(greaterThanEqual(grid,vec2(0.))) && all(lessThan(grid,vec2(16384.)))){"
  "grid=max(grid-.5,vec2(0.));float code=waterCase(floor(grid));"
  "if(insideWater(floor(code/16.),fract(grid)))discard;"
  "water=abs(n.y)>.96 && insideWater(mod(code,16.),fract(grid));}"
  "if(water)col=mix(vec3(.059,.21,.24),horizon(),.58);"
  "float diffuse=max(0.,dot(n,sunWorld));float clear=1.-.82*overcast;"
  "vec3 fill=mix(vec3(.57,.65,.77),vec3(.81,.85,.89),overcast);"
  "vec3 key=mix(vec3(1.0,.60,.34),vec3(.99,.92,.80),smoothstep(.38,.92,daylight));"
  "vec3 lit=col*mix(vec3(.24,.32,.47),vec3(1.),daylight);"
  "if(regional==2 && animal==0 && tint.a>.499 && tint.a<.516){"
  "diffuse=.22+.78*abs(dot(faceN,sunWorld));"
  "key+=vec3(.51,.52,.21)*pow(max(0.,dot(normalize(relativePos),sunWorld)),4.);}"
  "lit*=mix(vec3(1.),fill+key*(.76*clear*diffuse),smoothstep(.04,.37,daylight));"
  "gl_FragColor=vec4(mix(lit,horizon(),1.-exp(-length(relativePos)*hazeDensity)),1.);}";
 GLuint vert=wildlife_shader(GL_VERTEX_SHADER,vs);if(!vert)return 0;
 GLuint frag=wildlife_shader(GL_FRAGMENT_SHADER,fs);if(!frag){glDeleteShader(vert);return 0;}
 GLuint program=glCreateProgram();glAttachShader(program,vert);glAttachShader(program,frag);
 glLinkProgram(program);glDeleteShader(frag);glDeleteShader(vert);
 GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);
 if(!ok){glDeleteProgram(program);SDL_SetError("Distant terrain shader link failed");return 0;}
 return program;
}

#define RAINIER_NOISE \
  "float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}" \
  "float noise(vec2 p){vec2 i=floor(p),u=fract(p);u=u*u*(3.-2.*u);" \
  "return mix(mix(hash(i),hash(i+vec2(1,0)),u.x),mix(hash(i+vec2(0,1)),hash(i+1.),u.x),u.y);}"
#define RAINIER_SKY \
  "vec3 skyColor(vec3 dir){" \
  "if(weatherKind==4)return horizon();float alt=max(0.,dir.y);vec3 col=mix(horizon(),mix(vec3(.012,.023,.064),vec3(.24,.48,.73),daylight),smoothstep(0.,.65,alt));" \
  "if(daylight<.38 && overcast<.8){vec2 dome=dir.xz/(1.+dir.y+.001);vec2 star=dome*300.;float seed=hash(floor(star));" \
  "float light=1.-smoothstep(.04,.33,length(fract(star)-.5));" \
  "col+=vec3(.79,.86,1.)*light*step(.975,seed)*(1.-smoothstep(.08,.38,daylight))*smoothstep(.01,.18,alt);}" \
  "vec2 p=dir.xz/max(.075,alt)*2.1+vec2(waterTime*.013,waterTime*.002);" \
  "float n=.64*noise(p)+.36*noise(2.1*p);if(richLight!=0)n=.87*n+.13*noise(4.4*p);" \
  "if(weatherKind==1 || weatherKind==3 || weatherKind==4)n=.64*noise(p*vec2(.38,1.6))+.36*n;" \
  "if(weatherKind==2 || weatherKind==5)n=.55*n+.45*noise(p*.62+vec2(4.,waterTime*.008));" \
  "float cloud=smoothstep(.52-.15*overcast,.78-.12*overcast,n)*smoothstep(.015,.14,alt);" \
  "float alignment=max(0.,dot(dir,sunWorld));float sunUp=smoothstep(.06,.42,daylight)*(1.-overcast);" \
  "vec3 sunlight=mix(vec3(1.,.57,.29),vec3(1.,.91,.72),smoothstep(.38,.94,daylight));" \
  "col+=sunlight*sunUp*(.19*pow(alignment,16.)+.78*smoothstep(.99990,.99998,alignment));" \
  "col=mix(col,mix(vec3(.13,.16,.22),vec3(.87,.88,.86),daylight),cloud);col=mix(col,horizon()*(.77+.14*n),.85*overcast*overcast);" \
  "float glow=poolFrame.w*(1.-smoothstep(.08,.64,daylight))*exp(-6.*alt);" \
  "col+=vec3(.16,.078,.032)*glow*(.75+cloud*.7+.48*overcast);" \
  "return weatherKind==5?mix(horizon(),col,smoothstep(.015,.08,alt)):col;}"
#define RAINIER_LAMP_GLOW \
  "vec3 lampGlow(vec3 ray,float depth){vec3 glow=vec3(0.);" \
  "for(int i=0;i<4;i++){vec3 d=marketLamps[i]-waterEye;float t=dot(d,ray);" \
  "if(t>.2 && t<min(depth+.32,45.)){vec3 miss=d-ray*t;float r=length(miss);" \
  "float halo=exp(-r*6.)*.33+exp(-abs(miss.y)*65.-r*3.)*.16;" \
  "glow+=halo*(1.-smoothstep(18.,45.,t))*(i==0?vec3(1.,.12,.04):vec3(1.,.70,.33));}}return glow;}"
#define RAINIER_GLASS \
  "vec3 n=normalize(cross(dFdx(relativePos),dFdy(relativePos)));" \
  "vec3 ray=normalize(relativePos);vec3 r=reflect(ray,n);" \
  "float edge=pow(1.-clamp(abs(dot(n,ray)),0.,1.),4.);" \
  "vec3 env=richLight!=0?skyColor(r):horizon();" \
  "gl_FragColor=vec4(mix(tint.rgb*(.32+.68*daylight),env,.72),.13+.57*edge);return;"

/* Sky and transparent city panes share the same atmosphere. Neither needs
 * road, survey or building material evaluation. Keep depth-write and blend
 * variants of those draws out of the much larger terrain program. */
static GLuint atmosphere_program(void){
 const char *vs="#version 120\n"
  "uniform vec3 waterEye;uniform int skyPass;varying vec3 pos,relativePos;varying vec4 tint;"
  "void main(){pos=gl_Vertex.xyz;relativePos=pos-waterEye;tint=gl_Color;"
  "gl_Position=skyPass!=0?gl_Vertex:gl_ProjectionMatrix*vec4(mat3(gl_ModelViewMatrix)*relativePos,1.);}";
 const char *fs="#version 120\n"
  "varying vec3 pos,relativePos;varying vec4 tint;"
  "uniform float daylight,overcast,waterTime,cityFade;uniform vec4 poolFrame,skyCamera;"
  "uniform vec3 waterEye,sunWorld,marketLamps[4];uniform vec2 bankCS;"
  "uniform int skyPass,richLight,weatherKind,underwater,marketNear;"
  REGIONAL_HORIZON
  RAINIER_NOISE
  RAINIER_SKY
  RAINIER_LAMP_GLOW
  "vec3 skyDirection(){vec2 uv=vec2(pos.x*skyCamera.z,-pos.y)*skyCamera.w;"
  "uv=vec2(dot(uv,bankCS),dot(uv,vec2(-bankCS.y,bankCS.x)));"
  "float cp=cos(skyCamera.y),sp=sin(skyCamera.y);float f=cp+uv.y*sp;"
  "return normalize(vec3(uv.x*cos(skyCamera.x)+f*sin(skyCamera.x),uv.y*cp-sp,f*cos(skyCamera.x)-uv.x*sin(skyCamera.x)));}"
  CITY_FADE_MAIN
  "if(skyPass!=0){vec3 ray=skyDirection();"
  "if(underwater!=0){gl_FragColor=vec4(mix(vec3(.035,.20,.21),vec3(.23,.56,.49),smoothstep(.25,1.,ray.y)),1.);return;}"
  "gl_FragColor=vec4(skyColor(ray)+(marketNear!=0?lampGlow(ray,1000.):vec3(0.)),1.);return;}"
  "if(underwater!=0){float beam=smoothstep(.68,.82,noise(pos.xz*.55+waterTime*.17));"
  "gl_FragColor=vec4(mix(tint.rgb*(.85+.28*beam),vec3(.035,.20,.21),1.-exp(-.068*length(relativePos))),1.);return;}"
  RAINIER_GLASS "}";
 GLuint vert=wildlife_shader(GL_VERTEX_SHADER,vs);if(!vert)return 0;
 GLuint frag=wildlife_shader(GL_FRAGMENT_SHADER,fs);if(!frag){glDeleteShader(vert);return 0;}
 GLuint program=glCreateProgram();glAttachShader(program,vert);glAttachShader(program,frag);
 glLinkProgram(program);glDeleteShader(frag);glDeleteShader(vert);
 GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);
 if(!ok){SDL_SetError("Atmosphere shader link failed");glDeleteProgram(program);return 0;}
 return program;
}

#include "forest_masks.h"

static GLuint rainier_program(void){
 const char *vs="#version 120\n"
  "uniform vec3 roadbedArea;uniform int roadbedPass;"
  "varying vec3 pos,relativePos;varying vec4 tint;varying float distanceToEye,wallLevel;"
  "uniform float mediumSamples,fineSamples;uniform int fitBaked;uniform sampler2D mediumDelta,fineDelta;uniform vec3 mediumWindow,fineWindow;"
  "float surveyOffset(vec2 uv,sampler2D grid,float samples){vec2 p=clamp(uv,0.,1.)*(samples-1.);vec2 cell=min(floor(p),vec2(samples-2.));vec2 f=p-cell;"
  "vec2 xy=(cell+.5)/samples;float step=1./samples;float b=texture2D(grid,xy+vec2(step,0.)).r,c=texture2D(grid,xy+vec2(0.,step)).r;"
  "if(f.x+f.y<=1.){float a=texture2D(grid,xy).r;return a+(b-a)*f.x+(c-a)*f.y;}"
  "float d=texture2D(grid,xy+step).r;return d+(c-d)*(1.-f.x)+(b-d)*(1.-f.y);}"
  "uniform float waterTime;uniform int richLight;uniform int weatherKind;"
  "attribute vec4 treeBase,treeShape;uniform int crownPass;"
  "uniform vec3 waterEye;uniform float poseBlend;uniform int animal;"
  // building_styles.window_levels encodes a local storey ordinate in the
  // existing float material channel. Decode before raster interpolation.
  "uniform int regional;"
  "void main(){wallLevel=-64.;pos=mix(gl_Vertex.xyz,gl_MultiTexCoord0.xyz,poseBlend);tint=gl_Color;"
  "if(crownPass!=0){vec3 q=gl_Vertex.xyz;"
  "pos=treeBase.xyz+vec3(q.x*treeShape.x-q.z*treeShape.y,"
  "(q.y==0.?treeShape.z:q.y)*treeBase.w,q.x*treeShape.y+q.z*treeShape.x);tint.g=treeShape.w;}"
  "if(roadbedPass==1)tint.a=.216;"
  "if(regional==2 && animal==0 && tint.a>=.375 && tint.a<.44140625){"
  "float code=tint.a*256.-96.;wallLevel=fract(code)*256.-32.;"
  "float kind=floor(code);tint.a=(kind+(kind<4.?226.:kind<12.?306.:314.))*.001;}"
  "vec2 site=gl_MultiTexCoord1.x<=-32768.?pos.xz:floor(pos.xz/512.)*512.+gl_MultiTexCoord1.xy*.125;"
  "if(fitBaked!=0 && !(roadbedArea.z>0. && all(lessThanEqual(abs(site-roadbedArea.xy),vec2(roadbedArea.z)))) && abs(tint.a-.193)>.0001 && abs(tint.a-.1905)>.0006 && (tint.a<.1969 || tint.a>.2191)){vec2 f=site-fineWindow.xy,m=site-mediumWindow.xy;"
  "if(fineWindow.z>0. && max(abs(f.x),abs(f.y))<=fineWindow.z)pos.y+=surveyOffset(.5+f/(2.*fineWindow.z),fineDelta,fineSamples);"
  "else if(mediumWindow.z>0. && max(abs(m.x),abs(m.y))<=mediumWindow.z)pos.y+=surveyOffset(.5+m/(2.*mediumWindow.z),mediumDelta,mediumSamples);}"
  "relativePos=pos-waterEye;"
  "if(regional==0 && animal==0 && abs(tint.a-.58)<.0001){"
  "float phase=waterTime*6.+pos.z*17.+pos.x*11.;"
  "relativePos.xy+=tint.r*vec2(.047*sin(phase),.09*sin(phase*1.6));}"
  // river_camp.arm encodes eight arms in .102 to .1098. Keep two pairs
  // anchored around the limb while a third releases and winds back on.
  "if(animal==0 && tint.a>=.10199 && tint.a<.1099){"
  "float code=(tint.a-.102)*1000.+.0001;float t=clamp(fract(code)*1.25,0.,1.);"
  "float side=2.*mod(floor(code),2.)-1.;float arc=t*3.96;"
  "if(code>=2. && code<4.){"
  "float lift=smoothstep(.01,.96,side*sin(waterTime*1.5-.76*t))*smoothstep(.05,.85,t);"
  "float r=.144+.082*(1.-t)+.045*exp(-9.*t);float next=arc-1.77*lift;"
  "relativePos.xy+=.54*((r+.055*lift)*vec2(sin(next),cos(next))-r*vec2(sin(arc),cos(arc)));"
  "relativePos.z+=side*.04*lift;}"
  "if(code>=6.){float phase=waterTime*1.91-4.8*t+side*1.41;"
  "relativePos.xyz+=.54*t*t*vec3(.076*cos(phase),.135*sin(phase),side*.103*sin(phase+.91));}}"
  "if(animal==0 && abs(tint.a-.1105)<.0001){"
  "float pulse=sin(waterTime*2.24);relativePos.y+=.012*pulse;relativePos.z+=.009*cos(waterTime*1.12);}"
  "if(richLight!=0 && animal==0 && ((tint.a>=.14099 && tint.a<=.14901) || (tint.a>=.15099 && tint.a<=.15901))){"
  "float t=(tint.a-(tint.a<.15?.141:.151))*125.;"
  "float gust=sin(pos.x*.7+pos.z*.93+waterTime*1.6);"
  "relativePos.xz+=vec2(.025,.011)*gust*t*t*(weatherKind==5?2.4:1.);}"
  // Bend only close leaf clusters and ground plants, in a coherent gust field.
  "if(richLight!=0 && animal==0 && (abs(tint.a-.515)<.0001 || abs(tint.a-.815)<.0001)){"
  "float gust=sin(dot(pos.xz,vec2(.37,.21))+waterTime*2.1);"
  "float bend=(weatherKind==5?.14:.055)*gust*(1.-smoothstep(25.,85.,length(relativePos)));"
  "relativePos.xz+=vec2(1.,.35)*bend;}"
  "vec4 eye=animal!=0?gl_ModelViewMatrix*vec4(pos,1.):vec4(mat3(gl_ModelViewMatrix)*relativePos,1.);"
  "distanceToEye=length(eye.xyz);gl_Position=gl_ProjectionMatrix*eye;"
  // Keep coplanar paint ahead of its asphalt through depth quantization.
  "if(regional==2 && animal==0 && abs(tint.a-.013)<.0001)"
  "gl_Position.z-=2.4e-7*min(450.,gl_Position.w);"
  "}";
 const char *fs="#version 120\n"
  "uniform vec3 roadbedArea;uniform int roadbedPass;"
  "varying vec3 pos,relativePos;varying vec4 tint;varying float distanceToEye,wallLevel;"
  "uniform vec4 supplies;uniform int camp;uniform int season;uniform int winterSnowCover;uniform float originY;uniform float hazeDensity;uniform float waterTime;uniform vec3 picked;uniform int highDetail;uniform int animal;uniform sampler2D forestShade;uniform sampler2D flightPhoto;uniform vec3 photoArea;uniform vec3 flightAreas[111];uniform int photoSlot;uniform int checkPhotoCoverage;uniform int coastPass;uniform int runwayCount;uniform vec4 runwayFrames[8];uniform vec2 runwaySizes[8];uniform float hiddenPlane;uniform int underwater;"
  RAINIER_NOISE
  "uniform sampler2D soundWater;uniform vec4 wakeFrame;uniform float wakeGain;"
  "uniform vec3 waterEye;uniform vec2 shadeCenter;uniform int regional;uniform vec3 sunWorld;uniform int richLight;uniform float daylight;uniform float overcast;uniform int weatherKind;"
  "uniform vec4 poolFrame;uniform sampler2D pools;"
  REGIONAL_HORIZON
  RAINIER_SKY
  /* The occupied shop has its own ceiling, daylight from the entrance,
     and up to twelve fixture and pedestrian footprints in door-local metres. */
  "uniform vec4 roomFrame,roomAxis,roomBlocks[12];uniform int roomCount;"
  "vec3 roomLight(vec3 albedo,vec3 n,vec3 p,bool dark){"
  "float w=roomFrame.w,endWall=roomAxis.z;vec2 axis=roomAxis.xy,side=vec2(-axis.y,axis.x);"
  "vec3 N=vec3(dot(side,n.xz),n.y,-dot(axis,n.xz));"
  "if(tint.a>.3409 && tint.a<.3421){float h=(tint.a-.341)*1000.;"
  "float band=smoothstep(.14,.17,h)*(1.-smoothstep(.44,.48,h));"
  "albedo=mix(albedo,vec3(.94,.90,.76),.77*band);"
  "if(h<.045 || h>.95)albedo=vec3(.69,.70,.69);"
  "if(h>.23 && h<.27)albedo*=.42;}"
  "if(tint.a>.3439 && tint.a<.3451){float h=(tint.a-.344)*1000.;"
  "albedo*=.56+.7*smoothstep(.08,.86,h);"
  "if(h>.965)albedo=vec3(.29,.24,.07);}"
  "if(richLight!=0 && abs(tint.a-.349)<.0001){"
  "float grain=noise(vec2((p.x+p.z)*2.,p.y*68.));albedo*=.80+.37*grain;}"
  "float windowLight=daylight/(1.+.16*p.z*p.z);"
  "vec3 fill=vec3(.39,.425,.47)+vec3(.33,.36,.39)*windowLight*(.6+.7*max(0.,-N.z));"
  "if(dark)return albedo*(fill-.31);"
  "bool ward=roomAxis.w<0.;float stepX=abs(roomAxis.w);"
  "float row=clamp(floor(p.x/stepX+.5),ward?-1.:-2.,ward?1.:2.);"
  "float dz=ward?(p.z<(.85+endWall*.31)?1.7:endWall*.62):clamp(p.z,.45,endWall-.45);"
  "vec3 d=vec3(stepX*row,3.17,dz)-p;"
  "vec3 hue=ward?vec3(.89,.96,1.):vec3(1.,.95,.84);"
  "float r2=dot(d,d);float diffuse=max(0.,dot(N,d))*inversesqrt(.25+r2);"
  "vec3 light=hue*(.14+diffuse*1.06)/(1.+.118*r2);"
  "float edge=min(w-abs(p.x),endWall-p.z);"
  "float ao=.74+.26*smoothstep(0.,.85,min(edge,min(p.y,3.28-p.y))+.42*abs(N.y));"
  "float gleam=0.;"
  "if(!ward){"
  // Cooler header, light under the shelf lip and the darker shelf recesses.
  "float rear=1.-smoothstep(.64,1.65,endWall-p.z);"
  "light+=vec3(.23,.31,.36)*rear*(1.-smoothstep(1.9,2.5,p.y));"
  "if(p.y<1.57 && p.z>3.48 && p.z<endWall-1.65){"
  "float recess=fract((p.y-.14)/.355);ao*=1.-.31*smoothstep(.58,1.,recess)*(1.-abs(N.y));}}"
  "if(p.y<.11 && N.y>.75){"
  "float gap=edge;for(int i=0;i<12;i++){if(i>=roomCount)break;"
  "vec4 box=roomBlocks[i];gap=min(gap,length(max(abs(p.xz-box.xy)-box.zw,vec2(0.))));}"
  "ao*=.50+.50*smoothstep(0.,.62,gap);"
  "if(richLight!=0){"
  // Intersect the reflected eye ray with the actual suspended strips.
  "vec2 ray=relativePos.xz/max(-relativePos.y,.05);"
  "vec2 hit=p.xz+vec2(dot(ray,side),-dot(ray,axis))*(3.17-p.y);"
  "float off=abs(hit.x-stepX*clamp(floor(hit.x/stepX+.5),ward?-1.:-2.,ward?1.:2.));"
  "float blur=.15+.08*length(ray);"
  "float ends=ward?min(abs(hit.y-1.7),abs(hit.y-endWall*.62))-1.25:max(.45-hit.y,hit.y-endWall+.45);"
  "gleam=.26*(1.-smoothstep(-blur,blur,ends))/(1.+off*off/(blur*blur));}}"
  "else if(richLight!=0 && p.y<2.3){vec2 xz=side*d.x-axis*d.z;"
  "vec3 H=normalize(vec3(xz.x,d.y,xz.y)*inversesqrt(r2+.01)-relativePos/max(.01,distanceToEye));"
  "gleam=.145*pow(max(dot(H,n),0.),22.)/(1.+.13*r2);}"
  "return (albedo*(fill+light)+hue*gleam)*ao;}"
  "uniform float cityFade;uniform int faultCount;uniform vec2 faults[8];uniform sampler2D circuit;uniform int streetLampCount;uniform vec4 streetLamps[8];uniform vec4 beacon;"
  // An elongated reflection on a rough water film. Resolve cross-track
  // error separately so a grazing view stretches the glint toward the eye.
  "float streak(vec3 d,vec3 ray){float t=dot(d,ray);if(t<=0.)return 0.;"
  "vec3 miss=d-ray*t;float width=.16+.044*t;"
  "vec3 q=miss*vec3(1.,.23,1.)/width;float blur=1.+dot(q,q);"
  "return 1./(blur*blur*(1.+.0015*t*t));}"
  "vec3 streetLight(vec3 surfaceColor,vec3 mirror,float wet){vec3 fire=vec3(0.),light=vec3(0.),shine=vec3(0.);for(int i=0;i<8;i++){if(i>=streetLampCount)break;"
  "vec4 lamp=streetLamps[i];vec3 d=(lamp.xyz-waterEye)-relativePos;float height=abs(lamp.w);"
  /* Height zero reserves a warm omnidirectional light for the indoor hearth. */
  "if(height==0.){float r2=dot(d,d);float pulse=.88+.08*sin(waterTime*7.)+.12*noise(vec2(waterTime*10.,3.));"
  "fire=surfaceColor*vec3(1.,.42,.12)*pulse*(1.-smoothstep(3.,20.,r2))*2.2/(1.+.95*r2);continue;}"
  /* Half a metre denotes a steady indoor fixture. Roll off softly at
     floor and ceiling instead of clipping the street cone across walls. */
  "if(height==.5){float r2=dot(d,d);float fall=(1.-smoothstep(8.,25.,r2))/(1.+.48*r2);"
  "fire+=surfaceColor*vec3(1.,.79,.57)*fall*1.38*(1.-.87*daylight);continue;}"
  /* Vehicle-powered beacon and rear marker spill, including on dark circuits.
   * Both use the same wet-road reflection as other local fixtures. */
  "if(lamp.w==-.875 || lamp.w==-.9375){float r2=dot(d,d);bool amber=lamp.w==-.875;"
  "float fall=amber?.68*(1.-smoothstep(5.,42.,r2)):.40*(1.-smoothstep(.3,6.,r2));"
  "vec3 hue=amber?vec3(1.,.40,.035):vec3(1.,.018,.008);"
  "light+=fall*hue;if(wet>0.)shine+=hue*fall*streak(d,mirror);continue;}"
  /* Yard fixtures share the existing eight sources. A negative quarter
   * is an upward solar spot. The flood fades from .75 to .51. */
  "if(height<.8){float r2=dot(d,d);if(r2>81.)continue;"
  "float power;vec3 hue=vec3(1.,.71,.42);"
  "if(lamp.w<0.){float cone=smoothstep(.72,.95,-d.y*inversesqrt(.04+r2));"
  "power=1.45*cone/(1.+.38*r2);}"
  "else if(height>.5){float spread=smoothstep(-.12,.42,d.y*inversesqrt(.04+r2));"
  "power=(height-.51)*5.1*spread*(1.-smoothstep(25.,81.,r2))/(1.+.13*r2);hue=vec3(.95,.93,.91);}"
  "else if(height<.2)power=.92*(1.-smoothstep(.3,2.6,r2))/(1.+3.*r2);"
  "else power=.95*(1.-smoothstep(5.,22.,r2))/(1.+.45*r2);"
  "light+=power*hue;if(wet>0.)shine+=hue*min(1.,power)*streak(d,mirror);continue;}"
  "if(d.y<0. || d.y>height+1.2)continue;float pool=1.-smoothstep(.12,1.,length(d.xz)/max(1.,d.y*(height>=10.?2.25:1.85)));"
  "vec3 hue=lamp.w>0.?vec3(1.,.63,.30):vec3(.88,.92,1.);"
  "light+=pool*pool*hue;if(wet>0.)shine+=hue*streak(d,mirror);}"
  "return fire+(surfaceColor*min(light,vec3(1.))+wet*shine)*(1.-smoothstep(.32,.64,daylight));}"
  "uniform int headlampCount;uniform vec4 headlights[8];"
  "vec3 roadLight(vec3 surfaceColor,vec3 mirror,float wet,float paint){float light=0.,shine=0.,returned=0.;for(int i=0;i<4;i++){if(i>=headlampCount)break;"
  "vec4 source=headlights[2*i],aim=headlights[2*i+1];vec3 d=relativePos-(source.xyz-waterEye);"
  "float along=dot(d.xz,aim.xy);if(along<=0. || along>68.)continue;"
  "float across=dot(d.xz,vec2(aim.y,-aim.x));float height=d.y-aim.z*along;"
  "float width=.48+aim.w*along;float side=1.-smoothstep(.22,1.,abs(abs(across)-source.w)/width);"
  "float cutoff=1.-smoothstep(-.015*along,.18+.012*along,height);"
  "if(side<=0. || cutoff<=0.)continue;"
  "float lower=smoothstep(-1.8-.24*along,-.95-.16*along,height);"
  "float range=distance(waterEye,source.xyz);float fade=1.-smoothstep(95.,145.,range);if(fade<=0.)continue;"
  "if(wet>0.){vec3 offset=source.w*vec3(aim.y,0.,-aim.x);"
  "shine+=fade*side*cutoff*(streak(offset-d,mirror)+streak(-offset-d,mirror));}"
  "float beam=fade*side*cutoff*lower*smoothstep(0.,2.,along)*(1.-smoothstep(36.,68.,along))/(1.+.00065*along*along);"
  // Road beads return light toward its source. Keep oncoming lights
  // from making paint glow at the viewer. Water weakens the return.
  "light+=beam;if(paint>0.)returned+=beam*(1.-smoothstep(2.,9.,range));}"
  "light+=paint*returned*(1.-.6*wet)*1.8;"
  "return vec3(1.,.95,.83)*((light/(1.+light))*(.14+surfaceColor*1.28)+wet*shine*.8);}"
  "uniform sampler2D groundDetail,quadGround,foliage;uniform sampler2D marketMaterials;uniform vec3 marketLamps[4];uniform int marketNear;"
  "vec2 marketSurfaceUV(){vec2 across=vec2(-.5299,.8480),along=vec2(-.8480,-.5299);"
  "vec2 local=vec2(dot(pos.xz,across),dot(pos.xz,along));"
  "vec3 normal=normalize(cross(dFdx(relativePos),dFdy(relativePos)));"
  "return abs(normal.y)>.65?local:vec2(abs(dot(normal.xz,across))>.7?local.y:local.x,pos.y);}"
  RAINIER_LAMP_GLOW
  "vec3 reflectedBank(vec3 ray){vec3 sky=skyColor(ray);"
  // The valley canopy texture stores crown heights at the actual tree sites.
  // Trace a short ray above the water plane; the far field uses the sky.
  "for(int i=1;i<=16;i++){float d=float(i)*(.8+.21*float(i));vec3 p=pos+d*ray;"
  "vec2 uv=p.xz/2048.+.5;if(max(abs(uv.x-.5),abs(uv.y-.5))>=.5)break;"
  "float crown=texture2D(forestShade,uv).r*85.;float hit=smoothstep(.0,1.4,crown-(p.y-pos.y));"
  "if(hit>.05){vec3 needles=vec3(.12,.24,.18)*(.74+.35*noise(p.xz*.35))*(.24+.76*daylight);"
  "return mix(sky,needles,hit);}}return sky;}"
  REGIONAL_WATER_AND_COVERAGE
  "uniform int excavationCount;uniform vec4 excavations[32];"
  "uniform int openingCount;uniform vec4 openingFrames[48],openingSections[48],openingWidths[48],openingBounds;"
  "bool insidePassage(){if(openingCount==0 || any(lessThan(pos.xz,openingBounds.xy)) || any(greaterThan(pos.xz,openingBounds.zw)))return false;"
  "for(int i=0;i<48;i++){if(i>=openingCount)break;vec4 f=openingFrames[i],s=openingSections[i];vec2 d=pos.xz-f.xy;"
  "float at=dot(d,f.zw);if(at<-.10 || at>s.x+.10)continue;vec4 w=openingWidths[i];vec2 sides=mix(w.xy,w.zw,clamp(at/s.x,0.,1.));"
  "float side=dot(d,vec2(f.w,-f.z));if(side < -sides.x || side>sides.y)continue;"
  "float h=pos.y-s.z-s.w*at;if(h>-.18 && h<s.y)return true;}return false;}"
  /* Home finishes. Local coordinates keep motifs aligned when the origin moves. */
  "float inkEdge(float d,float aa){return 1.-smoothstep(-aa,aa,d);}"
  "vec3 birdPaper(vec2 p,float aa){"
  "vec3 c=vec3(.105,.235,.25);vec3 ivory=vec3(.93,.86,.68);vec3 dark=vec3(.065,.115,.14);"
  "p.x+=.5*mod(floor(p.y),2.);vec2 q=fract(p)-.5;"
  /* A flowering branch between flights. */
  "vec2 s=q-vec2(.225,-.32);float branch=s.y+.035*cos(s.x*12.);"
  "float leaf=abs(fract((s.x+.25)*8.)-.5-branch*3.);"
  "float spray=min(abs(branch)-.003,length(vec2(leaf*.17,abs(branch)-.037))-.027);"
  "c=mix(c,vec3(.46,.57,.4),inkEdge(max(spray,abs(s.x-.057)-.162),aa));"
  "vec2 b=s-vec2(.19,.045);float a=atan(b.y,b.x+.00001);"
  "c=mix(c,vec3(.83,.51,.42),inkEdge(length(b)-.049-.009*cos(5.*a),aa));"
  "c=mix(c,ivory,inkEdge(length(b)-.017,aa));"
  /* Swept wings with separated primaries, a pale breast and a cheek patch. */
  "q=mat2(.96,-.28,.28,.96)*q;"
  "vec2 w=vec2(q.x+.07,abs(q.y));"
  "float span=w.y+.14*w.x;float u=w.x+.58*span*span;"
  "float wing=max(abs(u)-(.116+.019*sin(13.*span)-.135*span),span-.308-.014*cos(112.*u));"
  "vec3 feather=mix(vec3(.63,.56,.42),ivory,smoothstep(-.11,.1,u));"
  "feather=mix(feather,dark,.82*smoothstep(.19,.215,span+u*.42+.01*sin(u*100.)));"
  "feather*=.93+.07*cos(u*112.);"
  "c=mix(c,feather,inkEdge(wing,aa));"
  "float tail=max(abs(q.x+.258)-.062,abs(q.y)+.26*(q.x+.258)-.041);"
  "c=mix(c,ivory*.85,inkEdge(tail,aa));"
  "float body=length((q+vec2(.077,0.))*vec2(.42,1.))-.069;"
  "c=mix(c,mix(ivory,vec3(.54,.43,.31),smoothstep(-.05,.03,q.y)),inkEdge(body,aa));"
  "vec2 head=q-vec2(.261,.024);"
  "c=mix(c,vec3(.87,.55,.24),inkEdge(max(abs(head.y+.006)+.19*head.x-.018,abs(head.x-.05)-.028),aa));"
  "float neck=max(abs(q.y-.012-.012*sin(q.x*25.))-.018,abs(q.x-.155)-.108);"
  "c=mix(c,dark,inkEdge(min(neck,length(head)-.038),aa));"
  "c=mix(c,ivory,inkEdge(min(length(head+vec2(.015,.012))-.015,length(head-vec2(.012,.01))-.005),aa));"
  "return c;}"
  "vec3 fanPaper(vec2 p,float aa){"
  /* Overlapping fans. Each row sits half a repeat across from the last. */
  "float row=floor(p.y);vec2 q=vec2(fract(p.x+.5*row)-.5,fract(p.y)*.5);"
  "if(dot(q,q)>.25)q=vec2(.5-abs(q.x),q.y-.5);"
  "float r=length(q);float arc=abs(r-.469);"
  "float rays=abs(sin(9.*atan(q.y,abs(q.x)+.00001)))*r/9.;"
  "float gilt=min(arc-.007,max(rays-.0035,max(.25-r,r-.46)));"
  "vec3 c=mix(vec3(.17,.075,.16),vec3(.42,.13,.21),smoothstep(.15,.5,r));"
  "return mix(c,vec3(.88,.68,.43),inkEdge(min(gilt,abs(r-.25)-.005),aa));}"
  "vec3 hollyPaper(vec2 p,float aa){"
  "float row=floor(p.x);p.y+=.46*mod(row,2.);vec2 q=fract(p)-.5;"
  "float stem=q.x-.046*sin(q.y*6.283+row);"
  "vec3 c=mix(vec3(.91,.85,.72),vec3(.34,.47,.29),inkEdge(abs(stem)-.005,aa));"
  "float level=floor(p.y*4.);float v=(fract(p.y*4.)-.5)*.25;"
  "float side=mod(level,2.)*2.-1.;float u=stem*side;"
  "c=mix(c,vec3(.38,.49,.3),inkEdge(max(abs(v+.034-u*.20)-.003,abs(u-.053)-.057),aa));"
  "vec2 leaf=vec2((u+.112)*.58,v+u*.25);"
  "float edge=length(leaf)-.071-.01*cos(7.*atan(leaf.y,leaf.x+.00001));"
  "c=mix(c,vec3(.39,.51,.32)+.07*side,inkEdge(edge,aa));"
  "float seed=noise(vec2(row,level)*17.3);vec2 f=vec2((u-.143)*.67,v);"
  "float r=length(f);float a=atan(f.y,f.x+.00001)+seed*6.;"
  "float radius=.076+.027*seed+.009*cos(5.*a)+.003*cos(17.*a);"
  "vec3 petal=mix(vec3(.57,.13,.25),vec3(.97,.66,.55),seed);"
  "petal*=.98+.08*cos(5.*a)+.04*sin(28.*a);"
  "petal=mix(vec3(.37,.085,.16),petal,smoothstep(.014,.074,r));"
  "c=mix(c,petal,inkEdge(r-radius,aa));"
  "return mix(c,vec3(.97,.69,.3),inkEdge(r-.014,aa));}"
  "vec3 finishPrint(vec2 p,float id){"
  "if(id==12.){vec2 q=p*1.67;vec2 e=abs(fract(q)-.5);float seam=smoothstep(.483,.50,max(e.x,e.y));"
  "return vec3(.71,.70,.65)*(.90+.09*noise(q*12.)+.06*noise(q*47.)-.24*seam);}"
  "if(id>8.5){vec2 q=p*(id<9.5?vec2(.85):id<10.5?vec2(1.42,2.84):vec2(1.55,1.04));"
  "vec2 px=fwidth(q);float aa=clamp(max(px.x,px.y)*.65,.001,.055);"
  "if(id<9.5)return birdPaper(q,aa);if(id<10.5)return fanPaper(q,aa);return hollyPaper(q,aa);}"
  "if(id>6.5){vec2 q=p*vec2(4.4,10.);q.x+=.5*mod(floor(q.y),2.);"
  "vec2 edge=abs(fract(q)-.5);float grout=smoothstep(.44,.49,max(edge.x,edge.y));"
  "vec3 red=vec3(.52,.22,.13)*(.72+.36*noise(floor(q)*4.1)+.12*noise(q*12.));"
  "return mix(red,vec3(.35,.3,.25),grout)*(id>7.5?.36:1.);}"
  "if(id>5.5){vec2 q=p*vec2(.85,6.);q.x+=.29*floor(q.y);"
  "float g=noise(q*vec2(4.,18.));float seam=smoothstep(.459,.5,max(abs(fract(q.y)-.5),abs(fract(q.x)-.5)));"
  "return vec3(.69,.45,.24)*(.73+.29*noise(floor(q)*6.)+.15*g-.24*seam);}"
  "if(id>3.5){vec2 q=mat2(.707,.707,-.707,.707)*p*3.15;vec2 b=fract(q)-.5;"
  "vec3 c=mix(vec3(.14,.22,.23),vec3(.92,.85,.68),mod(floor(q.x)+floor(q.y),2.));"
  "if(id>4.5){float r=length(b);float a=atan(b.y,b.x+.00001);"
  "c=mix(vec3(.77,.46,.29),vec3(.94,.85,.67),smoothstep(.16,.18,abs(r-.27-.10*cos(8.*a))));"
  "if(abs(r-.29-.12*cos(8.*a))<.022 || r<.1)c=vec3(.12,.31,.33);}"
  "return mix(c,vec3(.57),smoothstep(.475,.5,max(abs(b.x),abs(b.y))));}"
  /* Botanical papers. Space the motifs in metres and soften the ink at
   * a distance so the fine stems don't flicker as the camera moves. */
  "bool fern=id>2.5;bool meadow=id>1.5 && !fern;"
  "vec3 paper=fern?vec3(.74,.78,.71):meadow?vec3(.88,.83,.73):vec3(.14,.22,.24);"
  "vec3 ink=fern?vec3(.56,.64,.56):meadow?vec3(.59,.61,.46):vec3(.34,.43,.38);"
  "vec2 q=p*(fern?vec2(1.8,1.15):meadow?vec2(2.1,1.75):vec2(1.5,1.05));"
  "vec2 pixel=fwidth(q);float aa=clamp(max(pixel.x,pixel.y),.003,.06);"
  "q.y+=.5*mod(floor(q.x),2.);"
  "vec2 cell=fract(q)-.5;float bend=.10*sin(6.28318*cell.y);"
  "float stem=cell.x-bend;float ribs=fern?8.:4.;"
  "float height=cell.y*ribs+.5;"
  "float side=mod(floor(height),2.)*2.-1.;"
  "float reach=stem*side;float tip=fract(height)-.5;"
  "float width=fern?.27:.21;"
  "float leaf=length(vec2((reach-.5*width)/(.5*width), (tip-reach*1.7+.22)/.21));"
  "float fill=1.-smoothstep(1.-aa*10.,1.+aa*10.,leaf);"
  "float line=1.-smoothstep(.006-aa,.006+aa,abs(stem));"
  "float taper=meadow?1.-smoothstep(.25,.38,abs(cell.y)):1.;"
  "vec3 c=mix(paper,ink,taper*max(.64*line,fill*(.76+.2*side)));"
  "if(meadow){vec2 bud=cell-vec2(.10,.25);"
  "float r=length(bud);float edge=.104+.019*cos(5.*atan(bud.y,bud.x+.00001));"
  "c=mix(c,vec3(.71,.47,.41),1.-smoothstep(edge-aa,edge+aa,r));"
  "c=mix(c,vec3(.86,.69,.44),1.-smoothstep(.026-aa,.026+aa,r));}"
  "return mix(c,paper,smoothstep(.025,.09,max(pixel.x,pixel.y)));}"
  CITY_POWER_AND_FADE
  /* The mapped grass/crop skin sits just above the terrain. Cut both
   * layers with the same passage footprint, leaving upright plants alone. */
  "bool groundLayer=regional==2 && tint.a>=.1969 && tint.a<=.2191;"
  "if(animal==0 && (groundLayer || abs(tint.a-.505)<.0001)){"
  "if(insidePassage())discard;if(groundLayer){"
  "if(roadbedPass==0 && roadbedArea.z>0. && all(lessThanEqual(abs(pos.xz-roadbedArea.xy),vec2(roadbedArea.z))))discard;"
  "if(tint.a<.218){if(hiddenGround(-1))discard;}else if(checkPhotoCoverage!=0 && hiddenGround(photoSlot))discard;}}"
  "if(underwater!=0){vec3 fog=vec3(.035,.20,.21);"
  "float beam=smoothstep(.68,.82,noise(pos.xz*.55+waterTime*.17));"
  "gl_FragColor=vec4(mix(tint.rgb*(.85+.28*beam),fog,1.-exp(-.068*distanceToEye)),1.);return;}"
  "if(hiddenPlane>0. && abs(tint.a-hiddenPlane)<.0002)discard;if(tint.a>.85 && tint.a<.89 && (season==1 || season==2 || (season==3 && tint.a<.87)))discard;if((abs(tint.a-.60)<.004 && supplies.x>.5)||(abs(tint.a-.61)<.004 && supplies.y>.5)||(abs(tint.a-.62)<.004 && supplies.z>.5)||(abs(tint.a-.63)<.004 && supplies.w<.5))discard;if((abs(tint.a-.57)<.005 && camp<1)||(abs(tint.a-.59)<.005 && camp<2))discard;if((abs(tint.a-.08)<.01 && picked.x>.5)||(abs(tint.a-.13)<.01 && picked.y>.5)||(abs(tint.a-.18)<.01 && picked.z>.5))discard;float alpha=1.;float reflection=0.;vec3 reflected=vec3(0.);float castShade=0.;vec3 marketSpec=vec3(0.);vec3 col=tint.rgb;if(tint.a>.9){vec2 p=pos.xz;"
  "float broad=noise(p*.015);float detail=distanceToEye<600.?(noise(p*.64)-.5)*(1.-smoothstep(80.,600.,distanceToEye)):0.;"
  "col*=.80+.40*broad+.30*detail;col+=vec3(.032,.024,-.013)*broad;"
  "if(highDetail!=0){float grit=noise(p*11.)-.5;float moss=noise(p*.18);"
  "col+=vec3(.075,.055,.026)*moss;col+=grit*vec3(.041,.037,.024)*(1.-smoothstep(6.,38.,distanceToEye));"
  "}"
  "if(regional!=0){float elev=pos.y+originY;float line=1920.+100.*sin(p.x*.0017)+55.*cos(p.y*.0021);"
  "float meadow=smoothstep(1480.,1650.,elev)*(1.-smoothstep(2100.,2380.,elev));"
  "if(meadow>0. && distanceToEye<380.){float drift=.65*noise(p*.115)+.35*noise(p*.38);float blades=noise(vec2(p.x*2.7,p.y*7.1));"
  "vec3 turf=mix(vec3(.18,.25,.12),vec3(.42,.45,.25),drift);"
  "if(season==1)turf=mix(vec3(.31,.19,.16),vec3(.55,.43,.23),drift);"
  "col=mix(col,turf*(.79+.41*blades),.72*meadow*(1.-smoothstep(90.,380.,distanceToEye)));}"
  "if(distanceToEye>65.){float stand=(1.-smoothstep(line-230.,line,elev))*smoothstep(.26,.69,noise(p*.018));"
  // Seen from flight, resolve patches of crowns, then merge them into
  // larger stands as the screen footprint outgrows an individual tree.
  "float footprintM=length(fwidth(p));"
  "float crowns=(noise(p*.16)-.5)*(1.-smoothstep(2.,9.,footprintM));"
  "float standLight=.85+.24*noise(p*.0035)+.32*crowns;"
  "vec3 canopy=col*vec3(.48,.71,.54)*standLight;"
  "col=mix(col,canopy,stand*smoothstep(65.,170.,distanceToEye));}}"
  "}"
  "if(tint.a>.935 && tint.a<.97){float grains=noise(pos.xz*24.);float stone=noise(pos.xz*6.);"
  "float lensing=sin(7.*pos.z+3.*sin(5.*pos.x+waterTime*.9)+waterTime)*sin(5.*pos.x+1.7*pos.z-waterTime*.8);"
  "col*=.84+.20*stone+.15*grains;col+=vec3(.10,.12,.095)*smoothstep(.60,.95,lensing)*daylight;}"
  "if(highDetail!=0 && tint.a>.46 && tint.a<.50){float bark=noise(vec2((pos.x+pos.z)*21.,pos.y*2.6));col*=.68+.6*bark;}"
  "if(highDetail!=0 && tint.a>.06 && tint.a<.20 && (tint.a<.101 || (tint.a>.119 && tint.a<.14) || tint.a>.16)){vec3 n=normalize(cross(dFdx(relativePos),dFdy(relativePos)));"
  "float wax=pow(abs(dot(n,normalize(vec3(-.42,.79,-.44)))),14.);col+=vec3(.28,.34,.43)*wax;}"
  "if(animal==0 && tint.a>.020 && tint.a<.040){"
  "vec2 wood=vec2(pos.x+.61*pos.z,2.7*pos.y-.18*pos.z);"
  "float patch=.66*noise(wood*2.4)+.34*noise(wood*7.);"
  "float grain=noise(vec2(wood.x*2.7,wood.y*16.)+patch);"
  "float moss=smoothstep(.16,.46,(tint.a-.030)/.009+.96*(patch-.52));"
  "vec3 cushion=mix(vec3(.15,.23,.075),vec3(.44,.52,.19),patch+ .28*(grain-.5));"
  "col=mix(col*(.6+.62*grain),cushion,moss);}"
  // Tint red encodes transverse position. Material encodes distance along
  // a curved blade, bough, crown or hanging tuft. Filter coverage in UV space.
  "bool shoot=tint.a>=.11299 && tint.a<=.11801;"
  "bool tree=tint.a>=.63999 && tint.a<=.64901;"
  "bool fern=tint.a>=.14099 && tint.a<=.14901;"
  "bool drape=tint.a>=.15099 && tint.a<=.15901;"
  "bool plant=animal==0 && (shoot || tree || fern || drape);"
  "if(plant){"
  "float t=clamp(shoot?(tint.a-.113)*200.:tree?(tint.a-.64)/.009:(tint.a-(fern?.141:.151))*125.,0.,1.);"
  "vec2 q=vec2(tint.r,t);"
  "float width=length(fwidth(q));"
  "vec4 tile=texture2D(foliage,q);"
  "float shape=shoot?tile.g:tree?tile.b:fern?tile.r:tile.a;"
  "float edge=mix(fern?.48:.395,.255,smoothstep(.013,.12,width));"
  "if(shape<edge)discard;"
  "float variation=.84+.28*noise(pos.xz*1.2+pos.y*.7);"
  "vec3 green=vec3(tint.g*(tree?.69:.64),tint.g,tint.b);"
  "if(fern)green=vec3(.24,.375,.187)*(.57+t*.58)*tint.g*2.45;"
  "if(drape)green=vec3(.335,.37,.175)*(.74+.48*tint.g);"
  "col=green*(.62+.68*shape)*variation;"
  "if(fern)col+=vec3(.16,.11,.05)*(1.-smoothstep(.003,.021,abs(q.x-.5)));"
  "}"
  // Distant crown vertices encode lateral position in red and height in alpha.
  "if(regional!=0 && tint.a>.539 && tint.a<.561){float h=(tint.a-.54)*50.;"
  "vec2 uv=vec2(tint.r,h);float shape=texture2D(foliage,uv).b;"
  "if(shape<mix(.38,.17,smoothstep(.01,.12,length(fwidth(uv)))))discard;"
  "float light=.65+.55*shape+.19*noise(pos.xz*1.4);col=vec3(.55*tint.g,tint.g,tint.b)*light;}"
  "if(regional==2 && abs(tint.a-.252)<.0001){"
  "float grain=noise(pos.xz*vec2(3.,54.))*.13+noise(pos.xz*vec2(.8,9.))*.16;"
  "float tile=mod(floor(pos.z*2.),2.);vec2 seam=abs(fract(pos.xz*vec2(.51,2.)+vec2(tile*.5,0.))-.5);"
  "float joint=smoothstep(.465,.495,max(seam.x,seam.y))*(1.-smoothstep(.08,.4,length(fwidth(pos.xz))));"
  "vec2 lamp=vec2(pos.x,mod(pos.z+12.,4.)-2.);float pool=exp(-.16*dot(lamp,lamp));"
  "col*=vec3(.68,.64,.59)+grain+.52*pool*vec3(1.,.88,.68)-.22*joint;}"
  "if(regional==2 && abs(tint.a-.253)<.0001){vec2 q=vec2(pos.x+pos.z,pos.y);"
  "float warm=exp(-.20*pow(mod(pos.z+12.,4.)-2.,2.));"
  "col*=vec3(.77,.73,.70)+.20*warm*vec3(1.,.87,.69)+.11*noise(q*10.);}"
  "if(regional==2 && abs(tint.a-.241)<.0001){vec2 uv=marketSurfaceUV();"
  "float patina=noise(uv*vec2(.45,.18));float grain=(noise(uv*19.)-.5)*(1.-smoothstep(.02,.10,length(fwidth(uv))));"
  "col*=.86+.24*patina+.14*grain;}"
  "if(regional==2 && abs(tint.a-.244)<.0001){vec3 ray=normalize(pos-waterEye);"
  "vec3 n=normalize(cross(dFdx(relativePos),dFdy(relativePos)));vec3 mirror=reflect(ray,n);"
  "float skyline=noise(mirror.xz*17.)*.21-.03;"
  "vec3 reflection=mix(vec3(.21,.23,.22),skyColor(vec3(mirror.x,max(.01,mirror.y),mirror.z)),smoothstep(skyline-.015,skyline+.025,mirror.y));"
  "col=mix(col,reflection,.28+.55*pow(1.-abs(dot(ray,n)),3.));}"
  "if(regional==2 && abs(tint.a-.251)<.0001){vec3 n=normalize(cross(dFdx(relativePos),dFdy(relativePos)));vec2 uv=vec2((abs(n.x)>abs(n.z)?pos.z:pos.x)*3.2,pos.y*8.);uv.x+=.5*mod(floor(uv.y),2.);"
  "vec2 edge=abs(fract(uv)-.5);float joint=smoothstep(.43,.49,max(edge.x,edge.y));"
  "col=mix(col*(.80+.32*hash(floor(uv))),vec3(.32,.29,.26),joint*.65);}"
  // Repeat photo detail in metres. The GPU mipmaps each surface independently.
  "if(regional==2 && ((tint.a>=.256-.0001 && tint.a<=.258+.0001)||abs(tint.a-.237)<.0001)){"
  "vec2 uv=marketSurfaceUV();"
  "vec4 scan=texture2D(marketMaterials,uv*(abs(tint.a-.237)<.0001?.42:.65));"
  "float detail=abs(tint.a-.237)<.0001?scan.b:(tint.a<.2565?scan.g:(tint.a<.2575?scan.r:scan.a));"
  "col*=.47+1.02*detail;}"
  "if(regional==2 && abs(tint.a-.259)<.0001){vec2 p=relativePos.xz+vec2(waterEye.x,waterEye.z);"
  "float blush=noise(p*23.);float skin=noise(p*370.)*(1.-smoothstep(.15,1.,length(fwidth(relativePos.xz*370.))));"
  "col*=vec3(.83+.25*blush,.71+.43*blush,.76+.31*blush)*(.94+.10*skin);}"
  // Dense layers on the lower Post Alley bricks. Filter sub-pixel pieces at distance.
  "if(regional==2 && abs(tint.a-.255)<.0001){vec2 uv=pos.zy*vec2(32.,38.);"
  "vec2 cell=floor(uv);float seed=hash(cell);vec2 q=fract(uv)-.5+.24*(vec2(seed,hash(cell+7.))-.5);"
  "float r=length(q*vec2(.84+.45*seed,.95));float aa=max(.035,min(.34,length(fwidth(uv))));"
  "vec3 gum=.49+.33*cos(6.283*(seed+vec3(.06,.39,.72)));"
  "col=mix(col,gum*(.82-.32*q.y)+.16*exp(-32.*dot(q+.17,q+.17)),1.-smoothstep(.35-aa,.50+aa,r));}"
  "if(regional==2 && (abs(tint.a-.237)<.0001||abs(tint.a-.254)<.0001)){"
  "vec2 paving=vec2(dot(pos.xz,vec2(-.5299,.8480)),dot(pos.xz,vec2(-.8480,-.5299)));"
  "vec2 brick=paving*(tint.a<.25?vec2(4.6,9.2):vec2(4.));brick.x+=.5*mod(floor(brick.y),2.);"
  "float joint=smoothstep(.41,.49,max(abs(fract(brick.x)-.5),abs(fract(brick.y)-.5)));"
  "float filtered=1.-smoothstep(.08,.45,length(fwidth(brick)));joint*=filtered;"
  "if(tint.a<.25){float kiln=hash(floor(brick));col*=mix(vec3(.97,.80,.72),vec3(.68,.63,.59),kiln*filtered);"
  "col=mix(col,vec3(.19,.17,.15),joint*.55);}"
  "float pool=(.22+.78*smoothstep(.21,.78,noise(pos.xz*.71)+.19*overcast))*(1.-.80*joint);vec3 incident=normalize(pos-waterEye);"
  "vec3 n=normalize(vec3(.024*(noise(pos.xz*7.)-.5),1.,.024*(noise(pos.zx*7.)-.5)));"
  "vec3 ray=reflect(incident,n);float fresnel=.10+.74*pow(1.-abs(dot(incident,n)),3.);"
  "vec3 sheen=skyColor(vec3(ray.x,max(.01,ray.y),ray.z));"
  "if(abs(tint.a-.254)<.0001){float opening=clamp(ray.y*1.4-abs(ray.x),0.,1.);sheen=mix(vec3(.20,.13,.11),sheen,opening);}"
  "col=mix(col*(1.-.24*pool),sheen,pool*fresnel*(.32+.64*overcast));"
  "if(marketNear!=0){for(int i=0;i<4;i++){vec3 d=marketLamps[i]-pos;float t=dot(d,ray);if(t>0.){"
  "vec3 missVec=d-ray*t;if(i==0){vec3 axis=vec3(-.5299,0.,.8480);"
  "vec3 lateral=axis-ray*dot(axis,ray);missVec-=lateral*clamp(dot(lateral,missVec)/max(.001,dot(lateral,lateral)),-6.6,6.6);}"
  "float miss=length(missVec);float streak=exp(-miss/(.21+.055*t))/(1.+.0018*t*t);"
  "marketSpec+=pool*streak*(.35+.65*overcast)*(i==0?vec3(.99,.13,.06):vec3(.98,.66,.30));}}}}"
  // Keep sub-metre details camera-relative, with a fixed world phase.
  "vec2 pavingUV=mod(relativePos.xz+mod(waterEye.xz,500.),500.);"
  // Worn concrete slabs: joints disappear smoothly below a pixel.
  "if(regional==2 && abs(tint.a-.260)<.0001){vec2 uv=pavingUV*.65;"
  "vec2 edge=.5-abs(fract(uv)-.5);float seam=min(edge.x,edge.y);float aa=max(.001,length(fwidth(uv)));"
  "float joint=(1.-smoothstep(.002,.006+aa,seam))*(1.-smoothstep(.01,.1,aa));"
  "float grit=texture2D(marketMaterials,pavingUV*.75).a;"
  "float gritBand=noise(pavingUV*2.5);float damp=smoothstep(.48,.75,gritBand)*exp(-seam*22.);"
  "col*=.72+.29*grit+.13*hash(floor(uv))-.38*joint-.16*damp;}"
  // Expansion joints and transfer-bay corner marks on the intermodal apron.
  "if(regional==2 && abs(tint.a-.246)<.0001){vec2 q=mat2(.9903,-.1392,.1392,.9903)*pos.xz;"
  "vec2 slab=abs(fract(q/6.+.5)-.5)*6.;vec2 aa=max(fwidth(q),vec2(.01));"
  "vec2 joints=(1.-smoothstep(vec2(0.),.025+aa,slab))*min(vec2(1.),.05/aa);"
  "col*=.82+.19*texture2D(marketMaterials,q*.65).a+.045*hash(floor(q/6.))-max(joints.x,joints.y)*.38;"
  "vec2 bay=abs(fract(q/vec2(12.,24.)+.5)-.5)*vec2(12.,24.);"
  "vec2 line=(1.-smoothstep(vec2(.06),.09+aa,bay))*min(vec2(1.),.14/aa);"
  "float corner=max(line.x*(1.-smoothstep(1.,1.3,bay.y)),line.y*(1.-smoothstep(.5,.8,bay.x)));"
  "col=mix(col,vec3(.72,.63,.40),corner*(.55+.23*noise(q*2.)));}"
  "if(richLight!=0 && regional==2 && abs(tint.a-.283)<.0001){float rib=(pos.x+pos.z)*23.;"
  "col*=.91+.12*cos(rib)*(1.-smoothstep(.4,3.,fwidth(rib)));}"
  // Horizontal lap siding or vertical board-and-batten on the dominant wall axis.
  "if(regional==2 && tint.a>.2839 && tint.a<.2861){float boards=tint.a<.2845?pos.y*5.5:(tint.a<.2855?pos.x:pos.z)*3.8;"
  "float aa=fwidth(boards);float edge=1.-smoothstep(.03,.19+aa,fract(boards));"
  "col*=1.+(.06-.30*edge)*(1.-smoothstep(.18,.9,aa));}"
  // Integrate the 15 cm stripe across the projected pixel. The wider
  // carrier is clipped to the same terrain triangles as the pavement.
  "bool stripe=regional==2 && animal==0 && abs(tint.a-.013)<.0001;"
  // Ground highways carry paint coordinates on the asphalt triangles.
  "bool highway=regional==2 && animal==0 && abs(tint.a-.2493)<.0001;"
  "float paintCoverage=0.;"
  "if(regional==2 && (stripe || highway || abs(tint.a-.249)<.0001)){vec2 p=pavingUV;"
  "if(highway)col=vec3(.25,.26,.265);"
  "if(stripe)col=vec3(.27,.28,.28);"
  "float grit=(noise(p*15.)-.5)*(1.-smoothstep(.025,.11,length(fwidth(p))));"
  "float aggregate=texture2D(marketMaterials,p*.8).a;"
  "col*=.64+.34*aggregate+.20*noise(p*.24)+.18*grit;"
  // Weathered crack seal. Filter the edge before it becomes subpixel.
  "if(richLight!=0 && distanceToEye<32.){float seam=noise(p*.33)+.04*noise(p*4.)-.51;"
  "float width=max(.008,fwidth(seam));"
  "col*=1.-.32*(.008/width)*(1.-smoothstep(.001,width,abs(seam)))*(1.-smoothstep(6.,32.,distanceToEye));}"
  "if(highway){float flags=floor(tint.b*4.);float hw=fract(tint.b*4.)*16.;"
  "float across=2.*hw*(tint.r-.5);float along=tint.g*128.;"
  "float aa=max(.001,fwidth(across)),endAA=max(.001,fwidth(along));"
  "float edge=hw-abs(across);float enabled=across<0.?mod(flags,2.):floor(flags*.5);"
  "float border=enabled*clamp((.14-edge)/aa+.5,0.,1.);"
  "float lane=across+hw-.6;float dist=abs(lane-3.6*floor(lane/3.6+.5));"
  // A distant stripe can be narrower than one pixel in either axis.
  // Integrate both edges of each dash, including its periodic end caps.
  "float crossMask=min(.14/aa,clamp((.07-dist)/aa+.5,0.,1.));"
  "float dash=crossMask*min(4./endAA,clamp((2.-abs(mod(along+6.,16.)-8.))/endAA+.5,0.,1.));"
  "paintCoverage=max(border,edge>2.?dash:0.)*(1.-smoothstep(.3,1.2,aa));"
  "col=mix(col,border>0. && across<0.?vec3(.86,.76,.45):vec3(.85,.85,.8),paintCoverage);}"
  "if(stripe){float d=tint.r-.5;float footprint=max(.0001,fwidth(d));"
  "float overlap=min(.075,d+.5*footprint)-max(-.075,d-.5*footprint);"
  "paintCoverage=clamp(overlap/footprint,0.,1.)*(1.-smoothstep(.4,1.55,footprint));"
  "if(paintCoverage<=0.)discard;col=mix(col,vec3(.85,tint.gb),paintCoverage);}}"
  "float wet=0.;vec3 roadMirror=vec3(0.),emission=vec3(0.);"
  "if(regional==2 && (stripe || highway || abs(tint.a-.249)<.0001 || abs(tint.a-.260)<.0001)){"
  "if(weatherKind==2 || weatherKind==5){"
  "vec3 incident=normalize(relativePos);vec3 n=normalize(cross(dFdx(relativePos),dFdy(relativePos)));"
  "float film=smoothstep(.26,.78,noise(pavingUV*.18));"
  "float rain=weatherKind==5?1.:.55;col*=1.-rain*(.25+.16*film)*(1.-.64*paintCoverage);"
  "float grazing=pow(1.-abs(dot(incident,n)),3.);"
  "roadMirror=reflect(incident,n);vec3 sky=horizon();"
  "wet=rain*(.35+.65*film)*(.38+.47*grazing);"
  "if(richLight!=0 && distanceToEye<125.){"
  "float ripple=noise(pavingUV*4.+vec2(waterTime*.63,0.))-.5;"
  "vec2 grain=fract(pavingUV*1.7)-.5;float phase=fract(waterTime*1.9+film*7.);"
  "float ring=(1.-phase)*(1.-smoothstep(.015,.056,abs(length(grain)-phase*.48)));"
  "float nearFilm=film*(1.-smoothstep(5.,24.,distanceToEye));"
  "roadMirror.xz+=grain*(.11*ring*nearFilm);roadMirror.y+=ripple*.075+ring*.06*nearFilm;"
  "wet=mix(rain*(.35+.65*film)*(.85+.55*ripple),wet,smoothstep(85.,125.,distanceToEye));"
  "sky+=vec3(.14,.16,.19)*nearFilm*ring;"
  "sky=mix(sky,vec3(.13,.17,.24)+daylight*.48,smoothstep(.01,.52,roadMirror.y));}"
  // Reflected skylight is already lit. Do not attenuate it a second time at night.
  "float sheen=(.14+.47*film)*grazing*rain;"
  "col*=1.-sheen;emission=sky*sheen;}"
  "if(weatherKind==6)col=mix(col,vec3(.82,.86,.87),smoothstep(.22,.76,noise(pos.xz*.26))*.73);}"
  // Street display windows have a warm or neutral interior behind the glass.
  "if(regional==2 && tint.a>.2939 && tint.a<.2951){"
  "float night=1.-smoothstep(.12,.68,daylight);"
  "float band=fract(pos.y*1.45);float shelf=smoothstep(.04,.14,band);"
  "vec3 shop=tint.a<.2945?vec3(.93,.51,.18):vec3(.68,.61,.43);"
  "emission=shop*night*(.25+.45*shelf)*(.76+.24*noise(pos.xz*2.));}"
  // Both lit and dark panes pick up a view-dependent sky and tree line.
  "if(regional==2 && animal==0 && (abs(tint.a-.296)<.0001 || abs(tint.a-.331)<.0001)){"
  "vec3 normal=normalize(cross(dFdx(relativePos),dFdy(relativePos))+vec3(1.e-9));"
  "vec3 ray=reflect(normalize(relativePos),normal);"
  "float horizon=.12*noise(ray.xz*23.)+.045*noise(ray.xz*91.);"
  "float sky=smoothstep(horizon-.045,horizon+.025,ray.y);"
  "col=mix(col,mix(vec3(.10,.18,.17),vec3(.56,.71,.81),sky),.48+.3*(1.-abs(dot(ray,normal))));"
  "float night=step(tint.a,.30)*(1.-smoothstep(.13,.62,daylight));"
  "emission=vec3(.74,.39,.16)*night*(.73+.18*sin(pos.y*29.));}"
  // Use the same collision material for the roof while weathering its shingles.
  "if(regional==2 && animal==0 && abs(tint.a-.001)<.0001 && distanceToEye<155.){"
  "vec3 rn=normalize(cross(dFdx(relativePos),dFdy(relativePos))+vec3(1.e-9));"
  "vec2 tile=pos.xz*vec2(3.,5.);tile.x+=.5*mod(floor(tile.y),2.);"
  "vec2 seam=.5-abs(fract(tile)-.5);float close=1.-smoothstep(.12,.87,length(fwidth(pos.xz*4.)));"
  "col*=1.+close*(.17*(hash(floor(tile))-.5)-.23*(1.-smoothstep(.0,.11,min(seam.x,seam.y))));"
  "if(pos.x<25000. && pos.x> -220000. && abs(pos.z)<230000. && season!=2){"
  "float damp=noise(pos.xz*.53)*.58+noise(pos.xz*4.)*.32+.15*rn.z;"
  "col=mix(col,vec3(.25,.32,.13)*(.78+.39*noise(pos.xz*9.)),smoothstep(.54,.72,damp)*.82*(1.-smoothstep(75.,155.,distanceToEye)));}}"
  /* 321-325 are solid exteriors. 326-330 carry the same finishes
   * beneath procedural glazing. Use eye-relative distances for small joints. */
  "if(regional==2 && animal==0 && tint.a>.3209 && tint.a<.3301 && distanceToEye<105.){"
  "float family=mod(floor(tint.a*1000.+.5)-321.,5.);"
  "vec3 normal=cross(dFdx(relativePos),dFdy(relativePos));bool xwall=abs(normal.z)>abs(normal.x);"
  "vec2 offset=vec2(xwall?relativePos.x:relativePos.z,relativePos.y);"
  "vec2 eye=vec2(xwall?waterEye.x:waterEye.z,waterEye.y);"
  "float close=1.-smoothstep(65.,105.,distanceToEye);"
  "if(family==3.){"
  "vec2 p=offset+mod(eye,128.);float fade=1.-smoothstep(.012,.06,length(fwidth(offset)));"
  "col*=1.+close*(.075*(noise((offset+eye)*1.5)-.5)+.21*fade*(hash(mod(floor(p*86.),11008.))-.5));"
  "}else{"
  "vec2 scale=family==0.?vec2(.175,.205):family==1.?vec2(.224,.076):family==2.?vec2(.61,.295):vec2(1.2,.68);"
  "vec2 uv=offset/scale+mod(eye/scale,128.);vec2 aa=max(fwidth(offset/scale),vec2(.001));"
  "float fade=close*(1.-smoothstep(.22,.86,max(aa.x,aa.y)));"
  "if(family!=4.)uv.x+=.5*mod(floor(uv.y),2.);"
  "vec2 cell=fract(uv);float dye=hash(mod(floor(uv),128.))-.5;"
  "vec2 edge=min(cell,1.-cell)*scale;vec2 px=aa*scale;"
  "float gap=family==1.?.005:.007;"
  "vec2 joint=(1.-smoothstep(vec2(0.),vec2(gap)+px,edge))*min(vec2(1.),vec2(gap)/px);"
  "if(family==0.){"
  "float shadow=1.-smoothstep(.01,.19+aa.y,cell.y);"
  "col*=1.+fade*(.25*dye-.16*joint.x-.33*shadow+.06*cell.y);"
  "}else{"
  "float seam=max(joint.x,joint.y);"
  "vec3 mortar=family==1.?vec3(.76,.69,.59):col*(family==2.?.48:.35);"
  "col=mix(col*(1.+fade*dye*(family==4.?.07:.23)),mortar,fade*seam);}}}"
  "bool cladBays=tint.a>.3259 && tint.a<.3301;"
  "bool styledWall=(tint.a>.3099 && tint.a<.3171)||cladBays;"
  "if(regional==2 && ((tint.a>.2259 && tint.a<.2291)||styledWall)){vec3 n=normalize(cross(dFdx(relativePos),dFdy(relativePos)));"
  "bool tower=abs(tint.a-.229)<.0001 || abs(tint.a-.227)<.0001;bool useX=tint.a>.2275;"
  "if(styledWall)useX=abs(n.z)>abs(n.x);vec2 offset=vec2(useX?relativePos.x:relativePos.z,relativePos.y);"
  "vec2 eye=vec2(useX?waterEye.x:waterEye.z,waterEye.y);"
  "vec2 bay=tower?vec2(1.65,3.65):vec2(2.8,3.15);"
  "if(abs(tint.a-.310)<.0001)bay=vec2(2.1,3.8);if(abs(tint.a-.311)<.0001)bay=vec2(3.8,3.5);"
  "if(cladBays)bay=tint.a>.3295?vec2(2.4,3.35):tint.a>.3285?vec2(3.6,3.1):vec2(2.65,3.3);"
  "bool ribbon=abs(tint.a-.312)<.0001;if(ribbon)bay=vec2(1.86,3.45);"
  "bool walkup=abs(tint.a-.315)<.0001;bool stone=abs(tint.a-.316)<.0001;"
  "bool loft=abs(tint.a-.317)<.0001;"
  "if(walkup)bay=vec2(3.45,3.05);if(stone)bay=vec2(3.25,4.25);if(loft)bay=vec2(4.65,3.65);"
  "vec2 span=bay*64.;vec2 uv=(offset+mod(eye,span))/bay;"
  "if(wallLevel> -48.)uv.y=max(0.,wallLevel);"
  "vec2 f=fract(uv),e=abs(f-.5);float detail=1.-smoothstep(.12,.55,length(fwidth(uv)));"
  "float glass=(1.-smoothstep(.32,.36,e.x))*(1.-smoothstep(.29,.33,e.y));"
  "if(cladBays){vec2 size=tint.a>.3295?vec2(.42,.33):tint.a>.3285?vec2(.31,.26):vec2(.24,.33);"
  "glass=1.-smoothstep(-.01,.015,max(e.x-size.x,e.y-size.y));"
  "float sill=(1.-smoothstep(.016,.035,abs(f.y-.48+size.y)))*step(e.x,size.x+.055);"
  "col=mix(col,vec3(.72,.69,.61),sill*.72*detail);}"
  "if(tower)glass=(1.-smoothstep(.46,.49,e.x))*(1.-smoothstep(.39,.42,e.y));"
  "if(ribbon){glass=(1.-smoothstep(.47,.50,e.x))*(1.-smoothstep(.21,.24,e.y));"
  "col*=1.-.20*smoothstep(.23,.24,e.y)*(1.-smoothstep(.24,.32,e.y))*detail;}"
  "if(walkup || stone || loft){"
  "float width=walkup?.21:(stone?.19:.395);float jamb=max(e.x-width,e.y-.32);"
  "if(stone)jamb=max(jamb,length(vec2(e.x,max(0.,f.y-.65)))-width);"
  "glass=1.-smoothstep(-.018,.006,jamb);"
  "col*=1.-.26*(1.-smoothstep(.0,.055,abs(jamb)))*detail;"
  "float lintel=(1.-smoothstep(.0,.026,abs(f.y-.158)))*step(e.x,width+.052);"
  "col=mix(col,vec3(.74,.70,.58),lintel*.82*detail);}"
  "vec2 block=floor(eye/span);if(wallLevel> -48.)block.y=0.;"
  "float unit=hash(floor(uv)+64.*block);vec3 mirror=reflect(normalize(relativePos),n);"
  "vec3 pane=mix(vec3(.13,.19,.22),vec3(.51,.63,.70),smoothstep(-.35,.45,mirror.y));"
  "pane*=.81+.25*unit;float blind=smoothstep(.60,.64,unit)*step(.61,f.y);"
  // Recess the blind and the back wall behind the frame. Use local
  // coordinates to keep the parallax stable far from the map origin.
  "float room=1.;if(richLight!=0 && glass>0. && dot(relativePos,relativePos)<6400.){"
  "vec2 slope=offset/(bay*max(1.,abs(dot(relativePos,n))));"
  "vec2 back=f-.5+slope*2.6;float corner=max(abs(back.x),abs(back.y));"
  "room=mix(1.,.58,smoothstep(.40,.47,corner));"
  "float slat=smoothstep(.26,.75,fract((f.y+slope.y*.16)*16.));"
  "blind*=.62+.38*slat;pane*=mix(1.,room,detail*.56);}"
  "pane=mix(pane,vec3(.53,.50,.44),.65*blind);"
  "float frame=smoothstep(.009,.027,e.x)*smoothstep(.009,.020,abs(f.y-.60));"
  "if(loft)frame*=smoothstep(.01,.025,abs(e.x-.20));"
  "if(walkup||loft||(!tower && !styledWall)||abs(tint.a-.310)<.0001){vec2 brick=(offset+mod(eye,vec2(24.,7.7)))/vec2(.24,.077);brick.x+=.5*mod(floor(brick.y),2.);"
  "vec2 edge=.5-abs(fract(brick)-.5);float joint=1.-smoothstep(.01,.08,min(edge.x,edge.y));"
  "float close=1.-smoothstep(.09,.48,length(fwidth(offset/vec2(.24,.077))));"
  "col*=.94+close*(.12*(hash(floor(brick))-.5)+.17*joint);}"
  "if(abs(tint.a-.313)<.0001){float board=pos.y*5.;col*=1.-.19*(1.-smoothstep(.02,.18,fract(board)))*(1.-smoothstep(.2,.8,fwidth(board)));}"
  "col*=.90+.12*noise(vec2(uv.x*1.7,uv.y*3.));"
  "col=mix(col,mix(vec3(.13,.16,.17),pane,frame),glass*detail);"
  "float on=smoothstep(.62,.67,unit)*(1.-smoothstep(.15,.63,daylight));"
  "emission=room*glass*detail*frame*on*mix(vec3(.84,.50,.21),vec3(.49,.54,.62),step(.91,unit))*(1.-.5*blind);}"
  "if(regional==2 && abs(tint.a-.219)<.0001 && photoArea.z>0.){vec2 extent=abs(pos.xz-photoArea.xy);if(max(extent.x,extent.y)>photoArea.z*.5)discard;"
  "col=texture2D(flightPhoto,(pos.xz-photoArea.xy)/photoArea.z+.5).rgb;}"
  "else if(regional==2 && tint.a>.2001 && tint.a<=.2191){vec3 photo=texture2D(forestShade,pos.xz/shadeCenter+.5).rgb;"
  "col=photo*(.93+.28*(tint.g-.30));}"
  "bool waterSurface=regional!=0 && (abs(tint.a-.20)<.0001 || abs(tint.a-.192)<.0001);"
  "bool ocean=coastPass!=0;float shoreline=0.;"
  "vec3 groundNormal=cross(dFdx(relativePos),dFdy(relativePos));"
  "if(ocean || (regional==2 && tint.a>=.1969 && tint.a<=.2191)){"
  "vec2 grid=(pos.xz+vec2(65536.,49152.))/8.;"
  "bool inMask=all(greaterThanEqual(grid,vec2(0.))) && all(lessThan(grid,vec2(16384.)));"
  "grid=max(grid-.5,vec2(0.));float code=inMask?waterCase(floor(grid)):0.;"
  "bool tidal=insideWater(floor(code/16.),fract(grid));"
  "if(ocean){if(!tidal)discard;waterSurface=true;"
  "if(richLight!=0 && code<240.){vec4 corners=mod(floor(floor(code/16.)/vec4(1.,2.,4.,8.)),2.);"
  "vec2 uv=fract(grid);vec2 edge=mix(corners.xz,corners.yw,uv.x);"
  "shoreline=1.-smoothstep(.43,.87,mix(edge.x,edge.y,uv.y));}}"
  "else if(inMask){if(tidal && animal==0)discard;waterSurface=abs(groundNormal.y)>.96*length(groundNormal) && insideWater(mod(code,16.),fract(grid));}}"
  "if(regional==2 && tint.a>=.1929 && tint.a<=.1941){vec3 bank=texture2D(forestShade,pos.xz/shadeCenter+.5).rgb;"
  "vec2 rock=vec2(pos.x+pos.z,pos.y)+pos.zx*.41;float grains=noise(rock*6.);"
  "float tide=smoothstep(.18,1.45,pos.y+.46*noise(rock*.62));"
  "col=mix(vec3(.19,.18,.15),mix(col,bank,.34),tide)*(.64+.43*noise(rock*1.6)+.28*grains);}"
  /* Break up untextured roof planes with staggered courses and weathering. */
  "if(regional==2 && animal==0 && richLight!=0 && abs(tint.a-.292)<.0001 && distanceToEye<230.){"
  "vec3 normal=normalize(groundNormal);vec2 q=abs(normal.x)>abs(normal.z)?pos.zx:pos.xz;"
  "vec2 tile=q*vec2(2.2,4.6);float aa=max(fwidth(tile.x),fwidth(tile.y));"
  "tile.x+=.5*mod(floor(tile.y),2.);float lap=1.-smoothstep(.02,.15+aa,fract(tile.y));"
  "float wear=noise(q*.56);col*=1.+(.21*(hash(floor(tile))-.5)-.25*lap)*(1.-smoothstep(.25,1.,aa));"
  "col=mix(col,vec3(.18,.22,.104),.37*smoothstep(.56,.87,wear)*(1.-smoothstep(85.,230.,distanceToEye)));}"
  /* Snow belongs to the landscape. Apply it to both base and photo terrain
   * after resolving water and before painting runways or drawing streets. */
  "if(regional==2 && animal==0 && season==2 && !waterSurface && (abs(tint.a-.292)<.0001 || "
  "(winterSnowCover!=0 && tint.a>=.1969 && tint.a<=.2191)))col=mix(vec3(.78,.83,.87),vec3(.96,.97,1.),noise(pos.xz*.33));"
  "if(regional==2 && animal==0 && tint.a>=.1969 && tint.a<=.2191){"
  "for(int i=0;i<8;i++){if(i>=runwayCount)break;vec4 strip=runwayFrames[i];vec2 d=pos.xz-strip.xy;"
  "float along=dot(d,strip.zw),across=abs(dot(d,vec2(strip.w,-strip.z)));vec2 size=runwaySizes[i];"
  "if(along>=0. && along<=size.x && across<=size.y){waterSurface=false;"
  "float aa=max(.025,fwidth(across));float stripe=1.-smoothstep(.65-aa,.65+aa,across);"
  "col=mix(vec3(.19,.20,.21),vec3(.94,.93,.80),stripe*float(mod(along,50.)<15.));break;}}}"
  "if(waterSurface && animal==0){"
  "vec2 chop=pos.xz*.26;float drift=noise(chop*.17);float fp=length(fwidth(chop));"
  "float wave=(noise(chop+vec2(waterTime*.55,drift*2.))-.5)*(1.-smoothstep(.4,2.,fp));"
  "wave+=.36*(noise(chop*3.+vec2(drift,-waterTime))-.5)*(1.-smoothstep(.12,.8,fp));"
  "float facing=abs(normalize(waterEye-pos).y);"
  "vec3 n=normalize(vec3(.18*wave,1.,.12*(drift-.5)));vec3 ray=reflect(normalize(pos-waterEye),n);"
  "col=mix(vec3(.059,.21,.24),skyColor(vec3(ray.x,max(.015,ray.y),ray.z)),.13+.56*pow(1.-facing,4.));"
  "if(shoreline>0.){col=mix(col,vec3(.15,.35,.32),shoreline*.52);"
  "float wash=smoothstep(.57,.96,shoreline+.18*wave+.16*sin(waterTime*1.3+drift*6.));"
  "col=mix(col,vec3(.78,.84,.79),wash*(.12+.38*noise(pos.xz*2.+waterTime*.5)));}"
  "vec3 sun=sunWorld;"
  "float glint=pow(max(0.,dot(ray,sun)),90.);col+=vec3(.70,.58,.39)*glint*daylight*(1.-overcast);"
  "col+=vec3(.045,.055,.055)*wave*(1.-smoothstep(12.,70.,length(fwidth(pos.xz))));"
  "if(wakeGain>0.){vec2 d=pos.xz-wakeFrame.xy;float astern=-dot(d,wakeFrame.zw);"
  "float crosswake=abs(dot(d,vec2(wakeFrame.w,-wakeFrame.z)));"
  "float trail=smoothstep(-2.,2.,astern)*(1.-smoothstep(20.,75.,astern));"
  "float ridge=(crosswake-2.-max(astern,0.)*(.08+.15*wakeGain))/(1.1+.025*max(0.,astern));"
  "float churn=exp(-crosswake*.42)*exp(-max(astern,0.)*.08);"
  "float foam=trail*(.40*exp(-ridge*ridge)+.53*churn)*wakeGain;"
  "col=mix(col,vec3(.76,.85,.83),foam*(.45+.55*noise(pos.xz*.85+waterTime*.65)));}}"
  "if(regional==2 && animal==0 && abs(tint.a-.299)<.0001)col=finishPrint((tint.rg-.5)*10.,floor(tint.b*16.+.5));"
  /* Glazing. Keep the real view through the window and add a grazing
   * reflection of the procedural sky. The glass draw never writes depth. */
  "if(regional==2 && animal==0 && abs(tint.a-.298)<.0001){"
  RAINIER_GLASS "}"
  "if(animal==0 && abs(tint.a-.297)<.0001){"
  /* Firebox coordinates travel with the house, even across terrain rebases. */
  "float t=waterTime,x=tint.r*2.-1.,h=tint.g;"
  "float u=x+h*(.13*sin(9.*h-t*5.)+.105*sin(t*7.+8.*x));"
  "float f=noise(vec2(5.*u,3.*h-t*3.))+.32*noise(vec2(12.*u,7.*h-t*5.));"
  "float heat=(1.-u*u)*(.36+.64*f)-h-.12;"
  "float sparks=step(.94,noise(vec2(36.*x,26.*h-t*11.)));"
  "if(heat<0. && sparks==0.)discard;"
  "vec3 ember=mix(vec3(1.,.19,.025),vec3(1.,.79,.21),smoothstep(0.,.32,heat));"
  "gl_FragColor=vec4(mix(ember,vec3(1.,.97,.72),smoothstep(.32,.64,heat)),1.);return;}"
  /* Front Street holiday bulbs. */
  "if(regional==2 && animal==0 && abs(tint.a-.291)<.0001){if(season!=2)discard;"
  "float fog=1.-exp(-distanceToEye*hazeDensity);gl_FragColor=vec4(mix(tint.rgb*(1.-.22*daylight),horizon(),fog),1.);return;}"
  // World-space clusters, shoots and needle tips. Fade subpixel octaves
  // toward their mean so distant foliage holds together during camera motion.
  "if(animal==0 && tint.a>=.499 && tint.a<.516){"
  "vec2 uv=vec2(.77*pos.x+.63*pos.z,pos.y*1.35+.35*pos.z);"
  "float footprint=length(fwidth(uv));float cluster=noise(uv*.82);"
  "float shoot=mix(noise(uv*2.9+cluster),.5,smoothstep(.12,.45,footprint));"
  "float tips=mix(noise(uv*9.7+shoot),.5,smoothstep(.035,.14,footprint));"
  "float cover=.55*cluster+.31*shoot+.14*tips;"
  "if(tint.a>.509 && cover<.42-.14*smoothstep(.4,1.8,footprint))discard;"
  "col*=.68+.65*cover;col+=vec3(.028,.047,.013)*smoothstep(.45,.77,cover);}"
  "if(regional==2 && abs(tint.a-.515)<.0001){"
  "if(season==2)discard;"
  "if(season==1)col=mix(vec3(.45,.17,.065),vec3(.80,.51,.13),noise(pos.xz*.16))*(.77+.30*noise(pos.xy));"
  "if(season==3)col=mix(col,vec3(.45,.63,.24),.46);}"
  "if(regional!=0 && abs(tint.a-.815)<.003){if(season==2)discard;if(season==1)col*=vec3(1.35,.98,.70);}"
  "if(regional!=0 && abs(tint.a-.83)<.005){float drift=.65*noise(pos.xz*.13)+.35*noise(pos.xz*.46);"
  "if(season==1){vec3 leaves=mix(vec3(.30,.085,.13),vec3(.69,.16,.20),smoothstep(.26,.54,drift));"
  "col=mix(leaves,vec3(.85,.54,.13),smoothstep(.55,.74,drift))*(.70+.66*tint.g);}"
  "if(season==2)col=mix(col,vec3(.77,.82,.83),.76);}"
  "if(tint.a>.65 && tint.a<.85){float seams=noise(vec2(pos.x*.006,pos.z*.036+sin(pos.x*.007)));"
  "col*=1.-.25*smoothstep(.60,.78,seams);}"
  "if(tint.a>.52 && tint.a<.54){float gravel=noise(pos.xz*3.6);"
  "float grains=noise(pos.xz*16.)-.5;col*=.75+.44*gravel+.20*grains*(1.-smoothstep(6.,22.,distanceToEye));}"
  "if(regional==0 && tint.a>.25 && tint.a<.45){vec2 flow=vec2(tint.r*12.-6.,tint.g*4096.-waterTime*.95);"
  "float current=noise(flow*vec2(.8,.38));float riffle=sin(flow.y*5.3+4.*current+flow.x*.8);"
  "col=mix(vec3(.105,.285,.275),vec3(.25,.44,.43),current);"
  "float facing=abs(normalize(waterEye-pos).y);float calm=1.-smoothstep(2.,10.,length((pos.xz-vec2(15.,8.))*vec2(1.,.7)));"
  "alpha=mix(.23,.095,calm)+.12*overcast+.08*(1.-calm)*smoothstep(.73,.99,riffle);"
  "float chop=(.018+.028*overcast)*(1.-.65*calm);"
  "vec3 normal=normalize(vec3(chop*(riffle+.6*sin(3.*flow.x+2.*current)),1.,chop*cos(3.8*flow.y+5.*current)));"
  "vec3 ray=reflect(normalize(pos-waterEye),normal);ray.y=max(.015,ray.y);"
  "reflected=reflectedBank(normalize(ray));float fresnel=.018+.94*pow(1.-facing,mix(3.5,7.,calm));"
  "alpha=alpha+(1.-alpha)*fresnel;reflection=fresnel/alpha;"
  "float fade=1.-smoothstep(25.,110.,distanceToEye);"
  "col+=vec3(.17,.21,.20)*fade*smoothstep(.82,.99,riffle)*smoothstep(.46,.80,current);}"
  "if(highDetail!=0 && animal!=0 && distanceToEye<16.){float strands=noise(vec2((pos.x+.3*pos.z)*55.,(pos.y+.15*pos.x)*245.));"
  "col*=1.+.20*(strands-.5)*(1.-smoothstep(3.,16.,distanceToEye));}"
  // Nearby forest floor. Sample the same soil at the same world position
  // on coarse and fine meshes. The valley has separate surveyed trail ribbons.
  "bool hoh=abs(tint.a-.974)<.0001;"
  "bool path=abs(tint.a-.530)<.0001 && regional==0;"
  "bool soil=animal==0 && (hoh || path || (regional==0 && tint.a>.979));"
  "if(soil && length(relativePos)<140.){"
  "vec2 p=pos.xz;"
  "float fine=1.-smoothstep(.015,.14,length(fwidth(p)));"
  "vec4 grain=texture2D(groundDetail,p*.39);"
  "float chips=noise(p*vec2(27.,48.)+grain.a*4.);"
  "float moss=.56*noise(p*.62)+.26*noise(p*3.6)+.18*grain.g;"
  "float carpet=smoothstep(.35,.69,moss+.24*fine*(chips-.5));"
  "float centre=1.35*sin(p.y*.132)-.104*p.y;"
  "float wear=hoh?(1.-smoothstep(.6,1.28,abs(p.x-centre)+.62*(moss-.5))):0.;"
  "vec3 earth=mix(vec3(.24,.172,.122),vec3(.288,.343,.139),carpet);"
  "earth=mix(earth,mix(vec3(.275,.211,.154),vec3(.44,.348,.26),grain.a),path?1.:wear);"
  "earth*=.73+.51*grain.a+.39*fine*(chips-.47);"
  "if(richLight!=0 && fine>0.){"
  "vec2 cell=p*7.;vec2 d=fract(cell)-.5;float a=hash(floor(cell))*6.283;"
  "vec2 b=mat2(cos(a),sin(a),-sin(a),cos(a))*d;"
  "float edge=length(b*vec2(1.1,2.9));"
  "float litter=(1.-smoothstep(.26,.32,edge))*smoothstep(.39,.69,moss)*fine;"
  "earth=mix(earth,vec3(.48,.28,.105)*(.62+.09*a+.33*sign(b.y)),litter*.71);}"
  "col=mix(col,earth,1.-smoothstep(48.,140.,length(relativePos)));}"
  "if(tint.a>.9 && animal==0){float elev=pos.y+originY;"
  "if(season==1)col=mix(col,col*vec3(1.28,1.02,.76),.65);"
  "if(season==2 || season==3){float line=season==2?520.:1600.;"
  "float cover=smoothstep(line-95.,line+150.,elev+110.*noise(pos.xz*.045));"
  "col=mix(col,vec3(.79,.85,.88),cover*.88);}}"
  /* Regional photographs and baked terrain need the same alpine shading.
   * Use the rendered triangle slope for rock exposure on steep faces. */
  "bool packLand=regional==1 && abs(tint.a-.197)<.0001;"
  "bool alpine=(groundLayer || packLand) && !waterSurface && animal==0 && pos.y+originY>1550.;"
  "if(alpine || (regional!=0 && tint.a>=.979 && pos.y+originY>2350.)){"
  "float up=clamp((tint.a-.98)*50.,0.,1.);float elev=pos.y+originY;"
  "float seams=.59*noise(pos.xz*.013)+.28*noise(pos.xz*.043)+.13*noise(pos.xz*.12);"
  "if(alpine)up=abs(groundNormal.y)*inversesqrt(max(dot(groundNormal,groundNormal),1.e-15));"
  "float line=smoothstep(2450.,3150.,elev);float retention=up+.48*(seams-.5)+.15*line;"
  // Filter wind lines and ice grains when a screen pixel spans several periods.
  "vec2 wind=vec2(pos.x+.31*pos.z,pos.z-.31*pos.x);"
  "float phase=wind.x*2.8+3.*noise(wind*.17);"
  "float ripple=cos(phase)*(1.-smoothstep(.6,2.8,fwidth(phase)));"
  "float grain=(noise(pos.xz*9.)-.5)*(1.-smoothstep(.025,.12,length(fwidth(pos.xz))));"
  "float light=clamp(dot(tint.rgb,vec3(.30,.59,.11)),0.,1.);"
  "vec3 rock=mix(vec3(.21,.22,.27),vec3(.48,.43,.42),seams)*(.89+.22*noise(wind*.9));"
  "vec3 snow=mix(vec3(.63,.73,.84),vec3(.96,.97,.98),smoothstep(.22,.85,light));"
  "vec2 crust=vec2(wind.x+.38*pos.y,wind.y-.61*pos.y);"
  "float flecks=(noise(crust*32.)-.5)*(1.-smoothstep(.008,.045,length(fwidth(crust))));"
  "float grit=(noise(crust*6.)-.5)*(1.-smoothstep(.04,.24,length(fwidth(crust))));"
  "rock*=1.+.31*grit+.17*flecks;"
  "snow+=vec3(.021*ripple+.033*grain+.045*(seams-.5)+.040*flecks);"
  "if(alpine){"
  "float band=season==2?1650.:season==3?1990.:2350.;"
  "float cover=smoothstep(band,band+470.,elev+380.*(seams-.5));"
  "float close=1.-smoothstep(35.,180.,length(relativePos));"
  "vec2 warp=wind*.21+vec2(seams*6.,noise(wind*.085)*2.);float drift=.6*noise(warp)+.4*noise(warp.yx*vec2(3.7,2.6));"
  "float relief=.54+.11*seams+.12*drift+.014*ripple+.14*grain+.055*flecks+.11*grit;"
  "snow=mix(vec3(.64,.78,.94),vec3(.99,.985,.98),smoothstep(.24,.84,drift+.17*(seams-.5)))*relief;"
  "float frost=smoothstep(.67,.94,retention+.12*drift);"
  "vec3 ice=mix(rock,snow,frost);"
  "col=mix(col,ice,cover*mix(.83,1.,close));}"
  "else col=mix(col,mix(rock,snow,smoothstep(.78,.94,retention)),smoothstep(2350.,2750.,elev));}"
  // Keep aerial colours at long range and preserve snow, water and paved streets.
  "bool earth=packLand || abs(tint.a-.521)<.0001 || tint.a>.979 || (regional==2 && tint.a>=.1969 && tint.a<=.2191);"
  // Interpolated vertex distances can be hundreds of metres off on coarse tiles.
  "float surfaceDistance=earth||ocean?length(relativePos):distanceToEye;"
  // The local mesh supplies the walls and floor inside each open cut.
  "if(excavationCount>0 && animal==0 && (soil || earth || fern) && surfaceDistance<90.){"
  "for(int i=0;i<32;i++){if(i>=excavationCount)break;vec4 f=excavations[i];vec2 d=pos.xz-f.xy;"
  "vec2 q=abs(vec2(dot(d,f.zw),dot(d,vec2(-f.w,f.z))));"
  "if(fern && q.x<2.43 && q.y<2.65)discard;"
  "q/=vec2(1.50,1.28);q*=q;if(dot(q,q)<1.)discard;}}"
  // Soil strata use world metres. Project onto the cut as well as the floor.
  "if(animal==0 && tint.a>=.4739 && tint.a<=.4761){"
  "vec2 uv=abs(tint.a-.474)<.0001?vec2(pos.x+pos.z,pos.y):vec2(pos.x-pos.z,pos.y+.7*pos.z);"
  "if(abs(tint.a-.475)<.0001)uv=vec2(pos.y,pos.x+pos.z);"
  "float knots=noise(uv*vec2(2.,6.));"
  "float grain=noise(vec2(uv.x*3.,uv.y*76.+knots*2.));"
  "float fiber=noise(uv*vec2(11.,215.));"
  "col=tint.rgb*(.66+.36*knots+.33*grain+.22*(fiber-.5));}"
  "if(animal==0 && abs(tint.a-.477)<.0001){"
  "vec2 p=pos.xz+pos.y*vec2(.73,1.28);col=tint.rgb;"
  "float chips=noise(p*43.);float stone=noise(p*13.7);"
  "float bedding=noise(vec2(p.x*3.+p.y,19.*pos.y+1.3*stone));"
  "float grain=texture2D(groundDetail,p*.82).a;"
  "col*=.51+.52*grain+.46*bedding+.38*(chips-.5);"
  "col=mix(col,vec3(.36,.315,.263)*(.56+.76*grain),smoothstep(.85,.97,stone+.18*(chips-.5)));}"
  "if(animal==0 && earth && !waterSurface && surfaceDistance<220. && pos.y+originY<2000.){"
  "vec4 tile=texture2D(groundDetail,pavingUV*.47);float near=1.-smoothstep(40.,220.,surfaceDistance);"
  "float green=smoothstep(.0,.061,col.g-max(col.b,col.r*.92));"
  "if(regional==0){col*=1.+(tile.a-.50)*.74*near;}"
  "else{float grass=dot(tile.rgb,vec3(.27,.63,.10));float grain=mix((tile.a-.50)*.72,(grass-.44)*.9,green);"
  "vec2 p=pavingUV;float patch=noise(p*.23)*.58+noise(p*1.1)*.42;"
  "float groundCover=smoothstep(.12,.42,col.g)*green*(1.-smoothstep(.52,.76,col.g));"
  "vec3 field=mix(vec3(.19,.28,.135),vec3(.42,.46,.22),smoothstep(.22,.79,patch));"
  "float tufts=texture2D(groundDetail,mat2(.8,.6,-.6,.8)*p*.19).g;"
  "field*=.74+.46*tufts;col=mix(col,field,near*.55*groundCover);"
  "col*=1.+(grain+.35*(patch-.5))*near;"
  "if(richLight!=0 && surfaceDistance<55.){float close=1.-smoothstep(12.,55.,surfaceDistance);"
  "float fleck=texture2D(groundDetail,p*1.83).a;col*=1.+close*.45*(fleck-.5);"
  "col=mix(col,vec3(.36,.24,.105),close*groundCover*smoothstep(.63,.82,patch)*smoothstep(.5,.75,fleck));}}"
  "vec2 delta=pos.xz-vec2(-9702.,47670.);"
  "if(regional==2 && abs(delta.x)<100. && abs(delta.y)<100.){"
  "vec2 axis=vec2(.647,.762);vec2 local=vec2(dot(delta,axis),dot(delta,vec2(-axis.y,axis.x)));"
  "float lawn=(1.-smoothstep(74.,80.,abs(local.x)))*(1.-smoothstep(26.,32.,abs(local.y+.09*local.x)));"
  "vec2 mask=texture2D(quadGround,(delta+128.)/256.).rg;"
  "vec3 turf=mix(vec3(.15,.25,.105),vec3(.36,.46,.23),smoothstep(.14,.62,tile.g))*(.94+.12*noise(pos.xz*.17));"
  "vec2 bricks=local*vec2(4.,8.);bricks.x+=.5*mod(floor(bricks.y),2.);"
  "vec2 seam=abs(fract(bricks)-.5);vec2 aa=max(fwidth(bricks),vec2(.012));"
  "vec2 mortar=smoothstep(vec2(.465)-aa,vec2(.49)+aa,seam);"
  "vec3 clay=mix(vec3(.46,.29,.22),vec3(.55,.36,.28),noise(floor(bricks)));"
  "clay=mix(clay,vec3(.57,.48,.40),max(mortar.x,mortar.y)*(1.-smoothstep(.2,.95,max(aa.x,aa.y))));"
  "col=mix(col,mix(turf,clay*(.90+.18*tile.a),smoothstep(.36,.64,mask.r))*(1.-mask.g*.34),lawn);}}"
  // Only the walking maps bind a height field here. The city reuses this
  // sampler for orthophotos. Project crown heights towards the actual sun
  // and let scattered skylight reach the forest floor below the live crown.
  "float rangeM=length(relativePos);"
  "float haze=1.-exp(-surfaceDistance*hazeDensity);"
  "vec3 faceN=groundNormal*inversesqrt(max(dot(groundNormal,groundNormal),1.e-14));"
  "float ambient=0.;"
  "bool wood=abs(tint.a-.112)<.0001 || abs(tint.a-.111)<.0001 || abs(tint.a-.48)<.0001;"
  "bool grove=regional!=2 && animal==0 && (soil || plant || wood || (tint.a>.979 && pos.y+originY<2190.) ||"
  "(tint.a>.499 && tint.a<.516) || tint.a<.041);"
  "if(grove && rangeM<240.){"
  "float footprint=regional==0?2048.:512.;"
  "vec2 uv=(pos.xz-shadeCenter)/footprint+.5;"
  "float fade=1.-smoothstep(.33,.48,max(abs(uv.x-.5),abs(uv.y-.5)));"
  "float height=texture2D(forestShade,uv).r*85.;"
  "ambient=fade*smoothstep(.3,29.,height);"
  "if(daylight>.06 && fade>0.){"
  "vec2 ray=sunWorld.xz/max(.32,sunWorld.y);"
  "float slope=soil?clamp(dot(faceN.xz,ray)/max(abs(faceN.y),.4),-.7,.7):0.;"
  "float shade=0.;"
  "for(int i=0;i<8;i++){"
  "if(highDetail==0 && i>=4)break;float k=float(i)*(highDetail==0?2.:1.);"
  "float level=1.8+k*(2.4+.62*k);"
  "float crown=texture2D(forestShade,uv+ray*(level/footprint)).r*85.;"
  "float dy=level*(1.+slope);"
  "float occlusion=smoothstep(-1.6,2.6,crown-dy)*smoothstep(.14,.54,dy/max(1.,crown));"
  "shade=max(shade,occlusion);}"
  "vec2 hit=pos.xz-ray*pos.y;"
  "float mottling=.53*noise(hit*.56)+.28*noise(hit*2.4)+.19*noise(hit*8.);"
  "castShade=shade*fade*(.32+.65*smoothstep(.29,.65,mottling));"
  "}"
  "float depth=(1.-exp(-rangeM*.011))*(1.-smoothstep(155.,240.,rangeM));"
  "haze+=(1.-haze)*depth*.33*daylight;"
  "if(soil)col*=1.-.25*smoothstep(27.,62.,height)*fade;"
  "}"
  "vec3 lit=col*mix(vec3(.24,.32,.47),vec3(1.),daylight);"
  "{"
  "float diffuse=max(0.,dot(faceN,sunWorld));"
  "float clear=1.-.82*overcast;"
  "vec3 fill=mix(vec3(.57,.65,.77),vec3(.81,.85,.89),overcast);"
  "vec3 key=mix(vec3(1.0,.60,.34),vec3(.99,.92,.80),smoothstep(.38,.92,daylight));"
  "if(grove){"
  "fill=mix(vec3(.66,.72,.70),vec3(.96,.96,.89),overcast)*(1.-.22*ambient);"
  "if(plant)diffuse=.25+.67*abs(dot(faceN,sunWorld));"
  "key*=vec3(1.74,1.67,1.42)*(1.-castShade);"
  "}"
  "if(regional==2 && animal==0 && tint.a>.499 && tint.a<.516){"
  "diffuse=.22+.78*abs(dot(faceN,sunWorld));"
  "key+=vec3(.51,.52,.21)*pow(max(0.,dot(normalize(relativePos),sunWorld)),4.);}"
  "lit*=mix(vec3(1.),fill+key*(.76*clear*diffuse),smoothstep(.04,.37,daylight));}"
  // Fixed indirect light in the bore. Pale upper walls catch the oblique
  // light from the twin fixture rows, even when it is night outside.
  "if(regional==2 && abs(tint.a-.248)<.0001){vec3 n=normalize(cross(dFdx(relativePos),dFdy(relativePos))+vec3(1.e-10));"
  "lit=tint.rgb*vec3(.97,.88,.74)*(.69+.44*(1.-abs(n.y)));}"
  // Nearby pendant and counter lamps illuminate surfaces in the covered arcade.
  "if(marketNear!=0){vec3 delta=pos-marketLamps[0];vec2 axis=vec2(-.5299,.8480),along=vec2(-.8480,-.5299);"
  "vec3 local=vec3(dot(delta.xz,axis),delta.y+4.25,dot(delta.xz,along)-1.45);"
  "if(local.x> -28. && local.x<57. && local.z>-.8 && local.z<8.8 && local.y<3.6){"
  "vec3 n=normalize(cross(dFdx(relativePos),dFdy(relativePos)));if(dot(n,waterEye-pos)<0.)n=-n;"
  "vec3 normal=vec3(dot(n.xz,axis),n.y,dot(n.xz,along));"
  "vec3 eyeDir=normalize(-relativePos);vec3 viewDir=vec3(dot(eyeDir.xz,axis),eyeDir.y,dot(eyeDir.xz,along));"
  "float spec=0.;float diffuse=0.;for(int i=0;i<2;i++){float spacing=i==0?4.:2.;"
  "vec3 d=vec3(spacing*floor(local.x/spacing+.5)-local.x,(i==0?2.77:2.86)-local.y,(i==0?2.69:5.15)-local.z);"
  "float dist2=max(.06,dot(d,d));vec3 lightDir=d*inversesqrt(dist2);"
  "diffuse+=max(0.,dot(normal,lightDir))*(2.1/(1.+dist2));"
  "spec+=pow(max(0.,dot(normal,normalize(lightDir+viewDir))),24.)/(1.+dist2);}"
  "lit=col*(vec3(.45,.39,.34)+daylight*vec3(.15,.22,.30)+vec3(1.,.79,.55)*diffuse);"
  "if(abs(tint.a-.256)<.0001){float bay=abs(mod(local.x+2.,4.)-2.);"
  "float post=length(vec2(bay,local.z+.825));float base=exp(-3.*post);"
  "float stall=exp(-2.*length(max(vec2(bay-1.65,abs(local.z-5.25)-.75),0.)));"
  "if(local.x> -2. && local.x<6.)stall=0.;lit*=1.-.38*stall-.24*base;}"
  "if(abs(tint.a-.256)<.0001||abs(tint.a-.244)<.0001||abs(tint.a-.259)<.0001)lit+=vec3(.67,.49,.30)*spec;}}"
  "bool darkBlock=unpowered();"
  /* The near flight tiles bake a porch pool into the walk. No per-house
   * uniforms or extra lights in the fragment loop. */
  "if(regional==2 && animal==0 && abs(tint.a-.332)<.0001){"
  "vec3 path=tint.b<.25?vec3(.59,.57,.53):tint.b<.75?vec3(.51,.40,.31):vec3(.44,.45,.41);"
  "float fall=darkBlock?0.:1.-smoothstep(0.,1.,length(vec2((tint.r-.82)*.52,tint.g)));"
  "lit=path*(.35+daylight*.55+vec3(1.,.68,.38)*fall*(1.-smoothstep(.08,.65,daylight)));}"
  "if(regional==2 && animal==0 && ((!darkBlock && abs(tint.a-.293)<.0001) || abs(tint.a-.2935)<.0001))lit=mix(vec3(1.,.65,.28),lit,smoothstep(.05,.8,daylight));"
  "if(regional==2 && abs(tint.a-.2475)<.0001)lit=tint.rgb;"
  "bool inRoom=false;"
  "if(regional==2 && animal==0 && roomFrame.w>0.){vec3 diff=pos-roomFrame.xyz;"
  "vec3 p=vec3(dot(diff.xz,vec2(-roomAxis.y,roomAxis.x)),diff.y,-dot(diff.xz,roomAxis.xy));"
  "inRoom=abs(p.x)<=roomFrame.w+.012 && p.z>=.005 && p.z<=roomAxis.z+.012 && p.y>-.1 && p.y<3.31;"
  "if(inRoom){bool tag=abs(tint.a-.350)<.0001;"
  "if(tag)col=texture2D(flightPhoto,tint.rg).rgb;"
  "lit=roomLight(col,faceN,p,darkBlock);"
  "if(tag && !darkBlock)lit=mix(lit,col,.48);}}"
  "if(!darkBlock){if(regional==2 && abs(tint.a-.247)<.0001)lit=tint.rgb;lit+=marketSpec+emission;}"
  "if(beacon.w!=0. && distanceToEye<100.){vec3 d=beacon.xyz-relativePos;"
  "float falloff=1.-smoothstep(.5,9.,length(d*vec3(1.,1.75,1.)));"
  "vec3 flash=beacon.w>0.?vec3(1.,.035,.018):vec3(.035,.19,1.);"
  "lit+=flash*abs(beacon.w)*(col*falloff+.82*wet*streak(d,roadMirror));}"
  "if(regional==2 && animal==0 && !inRoom && !waterSurface && poolFrame.z>0. && surfaceDistance<1400."
  " && (earth || stripe || highway || abs(tint.a-.249)<.0001 || abs(tint.a-.260)<.0001)){"
  "vec2 uv=(pos.xz-poolFrame.xy)*poolFrame.z+.5;vec3 field=texture2D(pools,uv).rgb;"
  "if(darkBlock)field.rg=vec2(0.);"
  "float fade=smoothstep(22.,65.,surfaceDistance)*(1.-smoothstep(940.,1400.,surfaceDistance))*(1.-smoothstep(.13,.66,daylight));"
  "vec3 spill=field.r*vec3(.38,.205,.07)+(field.g+field.b)*vec3(.27,.30,.35);"
  "lit+=spill*fade*(earth?.52:1.)*(.56+col*1.25+wet*.52);}"
  "if(regional==0 && animal==0 && abs(tint.a-.58)<.0001){"
  "if(streetLampCount==0)discard;"
  "float heat=clamp(1.-tint.r+.48*(noise(pos.xy*12.-vec2(0.,waterTime*3.))-.5),0.,1.);"
  "lit=vec3(1.1,.16+.78*heat*heat,.034+.22*pow(heat,5.));}"
  "if(!inRoom && streetLampCount>0 && distanceToEye<140.)lit+=streetLight(col,roadMirror,wet);"
  "if(headlampCount>0 && distanceToEye<220.){vec3 beam=roadLight(col,roadMirror,wet,paintCoverage);"
  "if(waterSurface){float ripple=noise(pos.xz*vec2(.95,5.2)+vec2(.6,-1.4)*waterTime);"
  "beam*=.22+1.35*ripple*ripple;}lit+=beam;}"
  // Cryptid skin. Break up the outline in moss and bark colours. Up close,
  // waves of rust pigmentation reveal the arms before they hide again.
  "if(animal==0 && tint.a>=.10199 && tint.a<=.11051){"
  "vec2 skin=vec2(pos.z+.43*pos.x,pos.y-.59*pos.x);"
  "float spots=.65*noise(skin*14.)+.35*noise(skin*52.);"
  "float reveal=(1.-smoothstep(4.,11.,distanceToEye))*smoothstep(-.7,.25,sin(waterTime*.68+pos.y*3.7+.35*pos.z)+1.65*(spots-.61));"
  "vec3 moss=mix(vec3(.27,.145,.067),vec3(.26,.37,.12),smoothstep(.33,.65,spots));"
  "vec3 alive=mix(moss,tint.rgb*vec3(1.13,1.05,.97),reveal);"
  "vec3 N=normalize(groundNormal);vec3 V=-normalize(relativePos);"
  "N*=sign(dot(N,V));vec3 L=normalize(vec3(.5,.8,-.4));"
  "float sheen=pow(max(0.,dot(N,normalize(V+L))),18.);"
  "lit=(alive*(.45+.58*spots)*(.51+.44*max(0.,dot(L,N)))+vec3(.12,.097,.075)*sheen)*(.14+.86*daylight);}"
  "if(animal==0 && abs(tint.a-.111)<.0001){"
  "vec2 p=vec2(pos.x+pos.y-.16*pos.z,pos.z);"
  "float bark=noise(p*vec2(77.,8.)+noise(p*8.)*1.9);"
  "lit*=.65+.64*bark+.19*noise(p*91.);}"
  "if(animal==0 && (abs(tint.a-.112)<.0001 || abs(tint.a-.111)<.0001 || (abs(tint.a-.48)<.0001 && rangeM<54. && highDetail!=0))){"
  "vec2 p=vec2(pos.x+.61*pos.z,pos.y);float warp=noise(p*vec2(2.7,1.1));"
  "float grain=.62*noise(p*vec2(18.,2.)+warp*2.)+.38*noise(vec2(pos.z-pos.x*.57,pos.y)*vec2(48.,6.));"
  "float moss=smoothstep(.51,.78,warp+.48*(noise(p*18.)-.5));"
  "lit*=mix(vec3(1.),mix(vec3(1.,.92,.86),vec3(.74,1.23,.49),moss)*(.13+1.12*grain+.49*noise(p*74.)),1.-smoothstep(24.,54.,rangeM));}"
  "if(marketNear!=0)lit+=lampGlow(normalize(pos-waterEye),distanceToEye);gl_FragColor=vec4(mix(mix(lit,reflected,reflection),horizon(),haze),alpha);}";
 GLuint vert=wildlife_shader(GL_VERTEX_SHADER,vs);if(!vert)return 0;
 GLuint frag=wildlife_shader(GL_FRAGMENT_SHADER,fs);if(!frag){glDeleteShader(vert);return 0;}
 GLuint program=glCreateProgram();glAttachShader(program,vert);glAttachShader(program,frag);
 glBindAttribLocation(program,6,"treeBase");glBindAttribLocation(program,7,"treeShape");
 glLinkProgram(program);glDeleteShader(frag);glDeleteShader(vert);
 GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);
 if(!ok){SDL_SetError("Rainier terrain shader link failed");glDeleteProgram(program);return 0;}
 return program;
}
#undef CITY_POWER_AND_FADE
#undef CITY_FADE_MAIN
#undef RAINIER_GLASS
#undef RAINIER_SKY
#undef RAINIER_NOISE
#undef RAINIER_LAMP_GLOW

/* Sample a blurred copy of the scene before drawing the sharp trail controls. */
static GLuint river_bloom_program(void){
 const char *vs="#version 120\n varying vec2 uv;void main(){uv=gl_Vertex.xy*.5+.5;gl_Position=gl_Vertex;}";
 const char *fs="#version 120\n varying vec2 uv;uniform sampler2D scene;uniform vec2 stepUV;"
  "uniform int advanced,reuse,edgeOnly;uniform float exposure,rain;uniform vec3 sunlight;"
  "uniform sampler2D previous,depthMap;uniform mat4 currentView,oldView;"
  "uniform vec2 extent;uniform vec4 jitter;uniform vec3 travel;"
  "float luma(vec3 c){return dot(c,vec3(.299,.587,.114));}"
  "float depthAt(vec2 coord){return .2/max(.000001,1.-texture2D(depthMap,coord).r/.99998);}"
  "vec2 project(vec3 p){return .5+.5*p.xy*vec2(1.,-1.)/(-p.z*extent);}"
  // March the reflected view ray against scene depth. Only nearly horizontal
  // surfaces below the eye receive glints. Fade misses into the analytic film.
  "vec3 glint(vec3 p,vec3 normal){vec3 ray=reflect(normalize(p),normal);"
  "float t=.40;for(int i=0;i<7;i++){vec3 q=p+t*ray;if(q.z>=-.2)break;"
  "vec2 hit=project(q)-jitter.xy;if(any(lessThan(hit,vec2(.001)))||any(greaterThan(hit,vec2(.999))))break;"
  "float gap=-q.z-depthAt(hit);if(gap>=0.){float limit=.24+t*.38;if(gap<limit){"
  // Rough asphalt spreads a reflected lamp most along the road. Jitter the
  // hit within a narrow vertical cone, keeping the seven-step depth budget.
  "vec2 cell=floor(gl_FragCoord.xy);"
  "float grain=fract(52.982*fract(dot(cell,vec2(.06711,.005837))))-.5;"
  "vec2 spread=vec2(.004,.024)*clamp(t/max(1.,-q.z),.15,1.);"
  "vec2 center=hit+grain*spread;"
  "vec3 c=.5*texture2D(scene,center).rgb+.25*(texture2D(scene,center+spread).rgb+texture2D(scene,center-spread).rgb);"
  "float fade=(1.-smoothstep(.55*limit,limit,gap))*(1.-smoothstep(8.,32.,t));"
  "return c*smoothstep(.18,.75,max(c.r,max(c.g,c.b)))*fade;}break;}t*=2.;}return vec3(0.);}"
  "vec3 bright(vec3 c){return c*smoothstep(.70,.99,max(c.r,max(c.g,c.b)));}"
  "void main(){vec2 px=stepUV;vec3 center=texture2D(scene,uv).rgb;"
  "vec3 left=texture2D(scene,uv-vec2(px.x,0.)).rgb,right=texture2D(scene,uv+vec2(px.x,0.)).rgb;"
  "vec3 up=texture2D(scene,uv+vec2(0.,px.y)).rgb,down=texture2D(scene,uv-vec2(0.,px.y)).rgb;"
  "float gx=luma(right)-luma(left),gy=luma(up)-luma(down);"
  "float contrast=max(abs(gx),abs(gy));vec3 color=center;"
  // Filter along high-contrast edges, leaving low-contrast texture intact.
  "if(contrast>.065){vec2 dir=vec2(-gy,gx)*px/contrast;"
  "vec3 aa=.5*(texture2D(scene,uv+.65*dir).rgb+texture2D(scene,uv-.65*dir).rgb);"
  "color=mix(center,aa,.85*smoothstep(.065,.24,contrast));}"
  "if(edgeOnly!=0){gl_FragColor=vec4(color,1.);return;}"
  "if(advanced!=0){float depth=depthAt(uv);vec3 point=vec3((uv+jitter.xy-.5)*2.*extent*vec2(1.,-1.),-1.)*depth;"
  // Derivatives need the entire quad even at depth discontinuities. Distant
  // pixels can then bypass normal reconstruction and camera transforms.
  "vec3 dx=dFdx(point),dy=dFdy(point);"
  "bool wet=rain>0. && depth<65.;bool historyNear=reuse!=0 && depth<550.;"
  "vec3 n=vec3(0.);if(depth<42. || wet){vec3 normal=cross(dx,dy);"
  "n=normal*inversesqrt(max(dot(normal,normal),1.e-14));}"
  // Screen-space contact shade. Ignore large depth steps at silhouettes.
  "if(depth<42.){float ao=0.;vec2 stepSize=px*clamp(60./depth,2.,12.);"
  "for(int i=0;i<4;i++){vec2 d=i<2?vec2(i==0?-1.:1.,0.):vec2(0.,i==2?-1.:1.);"
  "vec2 tap=uv+d*stepSize;float z=depthAt(tap);"
  "vec3 delta=vec3((tap+jitter.xy-.5)*2.*extent*vec2(1.,-1.),-1.)*z-point;"
  "float len=length(delta);ao+=max(0.,dot(-n,delta)/max(.01,len)-.16)*(1.-smoothstep(.14,1.,len));}"
  "color*=1.-.085*ao*(1.-smoothstep(26.,42.,depth));"
  // Follow a short ray toward the sun for near-field cast shadows.
  "vec3 light=mat3(currentView)*sunlight;float shade=0.;"
  "if(dot(-n,light)>.06){for(int i=1;i<=5;i++){vec3 q=point+light*(.085*float(i*i));"
  "vec2 at=project(q)-jitter.xy;if(q.z>-.2 || any(lessThan(at,vec2(0.))) || any(greaterThan(at,vec2(1.))))break;"
  "float gap=-q.z-depthAt(at);if(gap>.045+.002*depth && gap<.45){shade=1.-.13*float(i);break;}}}"
  "color*=1.-.30*shade*length(light)*(1.-smoothstep(22.,42.,depth));}"
  "if(historyNear || wet){vec3 world=point*mat3(currentView);"
  "if(historyNear){vec3 old=mat3(oldView)*(world+travel);"
  "if(old.z<-.2){vec2 coord=project(old)-jitter.zw;"
  "if(all(greaterThan(coord,vec2(0.))) && all(lessThan(coord,vec2(1.)))){"
  "vec3 lo=min(min(left,right),min(up,down)),hi=max(max(left,right),max(up,down));"
  "vec3 history=texture2D(previous,coord).rgb;"
  "float keep=.42*(1.-smoothstep(.12,.36,abs(luma(history)-luma(center))));"
  "color=mix(color,clamp(history,min(center,lo),max(center,hi)),keep);}}}"
  "if(wet && world.y<-.38 && abs(dot(n,currentView[1].xyz))>.95)"
  "color+=rain*.42*glint(point,n)*(1.-color);}}"
  "color*=exposure;"
  // Threshold each tap independently so even a single warm bulb gets a halo.
  "vec3 glow=bright(left)+bright(right)+bright(up)+bright(down);"
  // Expose independent reads to older GLSL compilers. Keep the original
  // order, bilinear offsets and per-tap knee, including tiny distant lights.
  "vec2 a=px*1.5,b=px*3.5;"
  "glow+=.63*bright(texture2D(scene,uv-a).rgb);"
  "glow+=.28*bright(texture2D(scene,uv-b).rgb);"
  "glow+=.63*bright(texture2D(scene,uv+vec2(-a.x,a.y)).rgb);"
  "glow+=.28*bright(texture2D(scene,uv+vec2(-b.x,b.y)).rgb);"
  "glow+=.63*bright(texture2D(scene,uv+vec2(a.x,-a.y)).rgb);"
  "glow+=.28*bright(texture2D(scene,uv+vec2(b.x,-b.y)).rgb);"
  "glow+=.63*bright(texture2D(scene,uv+a).rgb);"
  "glow+=.28*bright(texture2D(scene,uv+b).rgb);"
  "gl_FragColor=vec4(color+.115*glow*(1.-color),1.);}";
 GLuint v=wildlife_shader(GL_VERTEX_SHADER,vs);if(!v)return 0;
 GLuint f=wildlife_shader(GL_FRAGMENT_SHADER,fs);if(!f){glDeleteShader(v);return 0;}
 GLuint program=glCreateProgram();glAttachShader(program,v);glAttachShader(program,f);glLinkProgram(program);
 glDeleteShader(v);glDeleteShader(f);GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);
 if(!ok){glDeleteProgram(program);return 0;}return program;
}

/* Reserve the copy before shrinking the viewport. If it cannot be
 * allocated the current frame still renders at native size. */
static int river_color_target(struct gpu_scene *s,int w,int h){
 if(s->rainier_bloom_failed)return 0;
 glActiveTexture(GL_TEXTURE0);
 if(!s->rainier_color)glGenTextures(1,&s->rainier_color);
 glBindTexture(GL_TEXTURE_2D,s->rainier_color);
 if(s->bloom_w!=w||s->bloom_h!=h){
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
  glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,w,h,0,GL_RGBA,GL_UNSIGNED_BYTE,NULL);
  GLint allocated=0;glGetTexLevelParameteriv(GL_TEXTURE_2D,0,GL_TEXTURE_WIDTH,&allocated);
  GLint height=0;glGetTexLevelParameteriv(GL_TEXTURE_2D,0,GL_TEXTURE_HEIGHT,&height);
  if(allocated!=w || height!=h){s->rainier_bloom_failed=1;return 0;}
  s->bloom_w=w;s->bloom_h=h;
 }
 return 1;
}

/* Extra targets are allocated only for explicit High. Retain the raw scene
 * before bloom and the cabin, so neither can feed back into the next frame. */
static int history_targets(struct gpu_scene *s,int w,int h){
 if(s->history_w==w && s->history_h==h)return 1;
 s->history_valid=0;
 river_drop_targets(s);
 s->history_w=s->history_h=0;
 glActiveTexture(GL_TEXTURE0);
 for(int i=0;i<2;i++){
  GLuint *tex=i?&s->scene_z:&s->scene_history;
  if(!*tex)glGenTextures(1,tex);
  glBindTexture(GL_TEXTURE_2D,*tex);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,i?GL_NEAREST:GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,i?GL_NEAREST:GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
  glTexImage2D(GL_TEXTURE_2D,0,i?GL_DEPTH_COMPONENT24:GL_RGBA8,w,h,0,
               i?GL_DEPTH_COMPONENT:GL_RGBA,i?GL_UNSIGNED_INT:GL_UNSIGNED_BYTE,NULL);
  GLint tw=0,th=0;
  glGetTexLevelParameteriv(GL_TEXTURE_2D,0,GL_TEXTURE_WIDTH,&tw);
  glGetTexLevelParameteriv(GL_TEXTURE_2D,0,GL_TEXTURE_HEIGHT,&th);
  if(tw!=w || th!=h)return 0;
 }
 /* Pair the two existing history colors with the same depth texture.
  * Configure and validate once per resize. Retain the canvas copy path
  * if a driver can sample these formats but cannot render into them. */
 GLint canvas;
 glGetIntegerv(GL_FRAMEBUFFER_BINDING,&canvas);
 glGenFramebuffers(2,s->scene_fbo);
 for(int i=0;i<2;i++){
  if(!s->scene_fbo[i]){river_drop_targets(s);break;}
  glBindFramebuffer(GL_FRAMEBUFFER,s->scene_fbo[i]);
  glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,i?s->scene_history:s->rainier_color,0);
  glFramebufferTexture2D(GL_FRAMEBUFFER,GL_DEPTH_ATTACHMENT,GL_TEXTURE_2D,s->scene_z,0);
  if(glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE){
   river_drop_targets(s);
   break;
  }
 }
 glBindFramebuffer(GL_FRAMEBUFFER,canvas);
 s->history_w=w;s->history_h=h;
 return 1;
}
static void river_finish(struct gpu_scene *s,int x,int y,int w,int h,int rw,int rh,int effects,
                         int advanced,int direct_target,float rain,const float *view,const float *eye,const float *jitter,const float *sun,float direct){
 if(!river_color_target(s,rw,rh))return;
 if(effects && !s->rainier_bloom && !s->bloom_shader_failed){
  s->rainier_bloom=river_bloom_program();
  s->bloom_shader_failed=!s->rainier_bloom;
 }
 if(!direct_target)glCopyTexSubImage2D(GL_TEXTURE_2D,0,0,0,x,y,rw,rh);
 glViewport(x,y,w,h);
 glDisable(GL_DEPTH_TEST);glDisable(GL_BLEND);
 if(effects && s->rainier_bloom){
  glUseProgram(s->rainier_bloom);
  GLuint program=s->rainier_bloom;
  if(s->post.program!=program){
   s->post.program=program;
   s->post.step=glGetUniformLocation(program,"stepUV");
   s->post.advanced=glGetUniformLocation(program,"advanced");
   s->post.edge=glGetUniformLocation(program,"edgeOnly");
   s->post.sunlight=glGetUniformLocation(program,"sunlight");
   s->post.exposure=glGetUniformLocation(program,"exposure");
   glUniform1i(glGetUniformLocation(program,"previous"),1);
   glUniform1i(glGetUniformLocation(program,"depthMap"),2);
   s->post.reuse=glGetUniformLocation(program,"reuse");
   s->post.travel=glGetUniformLocation(program,"travel");
   s->post.extent=glGetUniformLocation(program,"extent");
   s->post.jitter=glGetUniformLocation(program,"jitter");
   s->post.old_view=glGetUniformLocation(program,"oldView");
   s->post.current_view=glGetUniformLocation(program,"currentView");
   s->post.rain=glGetUniformLocation(program,"rain");
  }
  glUniform2f(s->post.step,1.f/rw,1.f/rh);
  glUniform1i(s->post.advanced,advanced);
  glUniform1i(s->post.edge,effects==2);
  glUniform3f(s->post.sunlight,sun[0]*direct,sun[1]*direct,sun[2]*direct);
  glUniform1f(s->post.exposure,s->exposure);
  if(advanced){
   glActiveTexture(GL_TEXTURE1);glBindTexture(GL_TEXTURE_2D,s->scene_history);
   glActiveTexture(GL_TEXTURE2);glBindTexture(GL_TEXTURE_2D,s->scene_z);
   if(!direct_target)glCopyTexSubImage2D(GL_TEXTURE_2D,0,0,0,x,y,rw,rh);
   glActiveTexture(GL_TEXTURE0);
   float dx=eye[0]-s->last_eye[0],dy=eye[1]-s->last_eye[1],dz=eye[2]-s->last_eye[2];
   float dot=view[2]*s->last_view[2]+view[6]*s->last_view[6]+view[10]*s->last_view[10];
   glUniform1i(s->post.reuse,s->history_valid && dot>.976f && dx*dx+dy*dy+dz*dz<144.f);
   glUniform3f(s->post.travel,dx,dy,dz);
   glUniform2f(s->post.extent,.5543f*w/h,.5543f);
   glUniform4f(s->post.jitter,jitter[0],jitter[1],s->last_jitter[0],s->last_jitter[1]);
   glUniformMatrix4fv(s->post.old_view,1,GL_FALSE,s->last_view);
   glUniformMatrix4fv(s->post.current_view,1,GL_FALSE,view);
   glUniform1f(s->post.rain,rain);
  }
  glBegin(GL_TRIANGLE_STRIP);glVertex2f(-1,-1);glVertex2f(1,-1);glVertex2f(-1,1);glVertex2f(1,1);glEnd();
  glUseProgram(0);
  if(advanced){
   GLuint temp=s->scene_history;s->scene_history=s->rainier_color;s->rainier_color=temp;
   temp=s->scene_fbo[0];s->scene_fbo[0]=s->scene_fbo[1];s->scene_fbo[1]=temp;
   memcpy(s->last_eye,eye,sizeof(s->last_eye));memcpy(s->last_view,view,sizeof(s->last_view));
   memcpy(s->last_jitter,jitter,sizeof(s->last_jitter));s->history_valid=1;
  }
 }else{
  glUseProgram(0);glEnable(GL_TEXTURE_2D);glColor4f(1,1,1,1);
  glMatrixMode(GL_PROJECTION);glPushMatrix();glLoadIdentity();
  glMatrixMode(GL_MODELVIEW);glPushMatrix();glLoadIdentity();
  glBegin(GL_TRIANGLE_STRIP);
  glTexCoord2f(0,0);glVertex2f(-1,-1);glTexCoord2f(1,0);glVertex2f(1,-1);
  glTexCoord2f(0,1);glVertex2f(-1,1);glTexCoord2f(1,1);glVertex2f(1,1);
  glEnd();glPopMatrix();glMatrixMode(GL_PROJECTION);glPopMatrix();glMatrixMode(GL_MODELVIEW);
  glDisable(GL_TEXTURE_2D);
 }
}

/* Clip flat terrain strips and tall structures against their actual extents. */
/* Smaller opaque groups keep distant buildings and nearby vegetation
 * from pulling their off-screen neighbors into the draw. */
enum { RIVER_BATCH=192, CITY_BATCH=96, DETAIL_GROUP=RIVER_BATCH/8 };
static struct river_bounds river_vertex_bounds(const float *vertices,unsigned count){
 struct river_bounds bounds={0};
 /* Keep all three extrema in registers. Large photo meshes previously
  * crossed the entire interleaved vertex stream once per axis. */
 float lo[3]={vertices[0],vertices[1],vertices[2]},hi[3]={lo[0],lo[1],lo[2]};
 for(unsigned i=1;i<count;i++){
  for(unsigned a=0;a<3;a++){
   float v=vertices[7*i+a];
   if(v<lo[a])lo[a]=v;
   if(v>hi[a])hi[a]=v;
  }
 }
 for(unsigned axis=0;axis<3;axis++){
  bounds.extent[axis]=(hi[axis]-lo[axis])*.5f;
  bounds.center[axis]=lo[axis]+bounds.extent[axis];
  bounds.extent[axis]+=.02f;
 }
 return bounds;
}

static void river_bounds_build(struct river_bounds **output,const float *vertices,unsigned count,unsigned batch){
 free(*output);*output=calloc((count+batch-1)/batch,sizeof(**output));
 if(!*output)return;
 for(unsigned first=0;first<count;first+=batch){
  unsigned remaining=count-first;
  struct river_bounds *b=*output+first/batch;
  *b=river_vertex_bounds(vertices+7*first,remaining<batch?remaining:batch);
  /* Include the vertex shader's maximum storm gust at both view edges. */
  if(batch==CITY_BATCH){b->extent[0]+=.14f;b->extent[2]+=.05f;}
 }
}

/* Merge block bounds instead of rereading every vertex on the render thread.
 * Glass is a separate tail outside the opaque draw batches. */
static struct river_bounds river_mesh_bounds(const struct river_bounds *blocks,const float *mesh,unsigned count,unsigned panes,unsigned batch){
 if(!count || !blocks)return river_vertex_bounds(mesh,count+panes);
 struct river_bounds box=blocks[0];
 unsigned n=(count+batch-1)/batch;
 for(unsigned i=1;i<n+(panes!=0);i++){
  struct river_bounds part=i<n?blocks[i]:river_vertex_bounds(mesh+7*count,panes);
  for(int a=0;a<3;a++){
   float lo=fminf(box.center[a]-box.extent[a],part.center[a]-part.extent[a]);
   float hi=fmaxf(box.center[a]+box.extent[a],part.center[a]+part.extent[a]);
   box.center[a]=(hi+lo)*.5f;
   box.extent[a]=fmaxf(hi-box.center[a],box.center[a]-lo);
  }
 }
 return box;
}

struct river_frustum {
 float normal[6][3],offset[6];
 const struct gpu_scene *ground;
 int distant;
 float detail_scale;
 struct river_timer *probe;
 const float *photo,*retiring_eye;
 const struct river_raster *raster;
};
static struct river_frustum river_frustum_build(float x,float y,float z,float yaw,float pitch,
                                                float cb,float sb,float tx,float ty,float bottom,float far_clip){
 float sy=sinf(yaw),cy=cosf(yaw),sp=sinf(pitch),cp=cosf(pitch);
 float forward[]={cp*sy,-sp,cp*cy},side[]={cy,0,-sy},up[]={sp*sy,cp,sp*cy};
 struct river_frustum view={0};
 for(int axis=0;axis<3;axis++){
  float right=cb*side[axis]-sb*up[axis],top=sb*side[axis]+cb*up[axis];
  view.normal[0][axis]=forward[axis];
  view.normal[5][axis]=-forward[axis];
  view.normal[1][axis]=tx*forward[axis]+right;
  view.normal[2][axis]=tx*forward[axis]-right;
  view.normal[3][axis]=ty*bottom*forward[axis]+top;
  view.normal[4][axis]=ty*forward[axis]-top;
 }
 for(int i=0;i<6;i++){
  const float *n=view.normal[i];
  view.offset[i]=-n[0]*x-n[1]*y-n[2]*z-(i==0?.2f:0.f);
 }
 view.offset[5]+=far_clip;
 return view;
}

static int river_outside_view(const struct river_frustum *view,const struct river_bounds *b,float padding){
 for(int i=0;i<6;i++){
  const float *n=view->normal[i];
  float support=view->offset[i];
  for(int axis=0;axis<3;axis++)
   support+=n[axis]*b->center[axis]+fabsf(n[axis])*b->extent[axis];
  if(support+fabsf(n[1])*padding<0)return 1;
 }
 return 0;
}

#include "river_mesh.h"

/* The static surface precedes the contiguous wildlife poses. Keep triangle
 * offsets for culling and reuse exact vertices within nearby faces. */
static void river_upload_vertices(struct gpu_scene *s,const float *vertices,unsigned count,unsigned land,unsigned terrain,
                                  const float *anchors,unsigned ranges){
 /* Texcoord 1 holds a rigid survey sample in eighths of a metre, relative
  * to the vertex's 512 m tile. A sentinel keeps terrain conforming locally. */
 int16_t (*sites)[2]=ranges?malloc(terrain*sizeof(*sites)):NULL;
 if(sites){
  unsigned range=0;
  for(unsigned i=0;i<terrain;i++){
   while(range<ranges && i>=anchors[range*4+1])range++;
   sites[i][0]=INT16_MIN;sites[i][1]=0;
   if(range<ranges && i>=anchors[range*4]){
    const float *anchor=anchors+4*range+2;
    sites[i][0]=(int16_t)lrintf((anchor[0]-512.f*floorf(vertices[i*7]/512.f))*8.f);
    sites[i][1]=(int16_t)lrintf((anchor[1]-512.f*floorf(vertices[i*7+2]/512.f))*8.f);
   }
  }
 }
 const size_t stride=7*sizeof(float);
 unsigned *indices=land?malloc(land*sizeof(*indices)):NULL;
 s->land_saved=0;
 if(indices){
  unsigned unique=river_index_vertices(vertices,land,sites,indices);
  if((land-unique)*stride>land*sizeof(*indices)){
   if(!s->land_indices)glGenBuffers(1,&s->land_indices);
   glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,s->land_indices);
   glBufferData(GL_ELEMENT_ARRAY_BUFFER,land*sizeof(*indices),indices,GL_STATIC_DRAW);
   GLint allocated=0;glGetBufferParameteriv(GL_ELEMENT_ARRAY_BUFFER,GL_BUFFER_SIZE,&allocated);
   if(allocated==(GLint)(land*sizeof(*indices))){
    s->land_saved=land-unique;
    glBufferData(GL_ARRAY_BUFFER,(count-s->land_saved)*stride,NULL,GL_STATIC_DRAW);
    float chunk[1024*7];
    unsigned written=0;
    for(unsigned i=0;i<land;i++){
     if(indices[i]!=written)continue;
     if(sites && written!=i)memcpy(sites[written],sites[i],sizeof(*sites));
     memcpy(chunk+7*(written%1024),vertices+7*i,stride);
     if(++written%1024==0)glBufferSubData(GL_ARRAY_BUFFER,(written-1024)*stride,1024*stride,chunk);
    }
    unsigned tail=written%1024;
    if(tail)glBufferSubData(GL_ARRAY_BUFFER,(written-tail)*stride,tail*stride,chunk);
    if(count>land)glBufferSubData(GL_ARRAY_BUFFER,unique*stride,(count-land)*stride,vertices+7*land);
   }
  }
  free(indices);
 }
 if(!s->land_saved){
  glDeleteBuffers(1,&s->land_indices);s->land_indices=0;
  glBufferData(GL_ARRAY_BUFFER,count*stride,vertices,GL_STATIC_DRAW);
 }
 if(sites){
  if(!s->survey_anchors)glGenBuffers(1,&s->survey_anchors);
  glBindBuffer(GL_ARRAY_BUFFER,s->survey_anchors);
  GLint size=(GLint)((terrain-s->land_saved)*sizeof(*sites)),allocated=0;
  glBufferData(GL_ARRAY_BUFFER,size,sites,GL_STATIC_DRAW);
  glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&allocated);
  if(allocated!=size){glDeleteBuffers(1,&s->survey_anchors);s->survey_anchors=0;}
  glBindBuffer(GL_ARRAY_BUFFER,s->rainier_buffer);
  free(sites);
 }else{
  glDeleteBuffers(1,&s->survey_anchors);s->survey_anchors=0;
 }
}

/* A conservative 3D diameter per triangle, not the footprint of
 * the street. A mixed material group stays on the full draw path. */
static float detail_span(const float *vertices,unsigned count){
 float largest=0.f;
 for(unsigned i=0;i+2<count;i+=3){
  const float *v=vertices+7*i;
  float m=v[6];
  if(m!=v[13] || m!=v[20] || (m>=.19f && m<=.22f) ||
     (m>=.2469f && m<=.2476f) || (m>=.2929f && m<=.2936f))return INFINITY;
  float d2=0.f;
  for(int a=0;a<3;a++){
   float d=fmaxf(fabsf(v[a]-v[a+7]),fmaxf(fabsf(v[a]-v[a+14]),fabsf(v[a+7]-v[a+14])));
   d2+=d*d;
  }
  largest=fmaxf(largest,d2);
 }
 return sqrtf(largest);
}

/* Only skip an entire batch when every face is regional ground and
 * resident photos cover its full bounds. Mixed and edge batches use hiddenGround. */
static void mark_regional_ground(struct gpu_scene *s,const float *vertices,unsigned count){
 s->ground_blocks=0;
 if(!s->river_blocks)return;
 for(unsigned first=0;first<count;first+=RIVER_BATCH){
  unsigned end=count-first<RIVER_BATCH?count:first+RIVER_BATCH,i=first;
  for(;i<end;i++){
   float material=vertices[7*i+6];
   if(material<.1969f || material>=.218f)break;
  }
  if(i==end){
   s->river_blocks[first/RIVER_BATCH].ground_only=1;
   s->ground_blocks=first/RIVER_BATCH+1;
   continue;
  }
  /* One retaining wall should not keep a whole row of fixtures
   * alive. Round each eight-triangle group up to half metres. The
   * sentinel preserves continuous terrain, shore and lights. */
  struct river_bounds *block=&s->river_blocks[first/RIVER_BATCH];
  float largest=0.f;
  for(unsigned part=first;part<end;part+=DETAIL_GROUP){
   unsigned limit=end-part<DETAIL_GROUP?end:part+DETAIL_GROUP;
   float span=detail_span(vertices+7*part,limit-part);
   largest=fmaxf(largest,span);
   block->span[(part-first)/DETAIL_GROUP]=span>=127.f?255:(unsigned char)ceilf(2.f*span);
  }
  block->detail_span=largest;
 }
 s->coverage_changed=1;
}

/* The 9 by 9 horizon cache uses world cells modulo nine on both axes.
 * Check the stored coordinates too: a recycled slot may cover another cell. */
static int horizon_covers_bounds(const struct gpu_scene *s,const struct river_bounds *b){
 const float width=32768.f;
 int x0=(int)floorf((b->center[0]-b->extent[0])/width+.5f);
 int x1=(int)floorf((b->center[0]+b->extent[0])/width+.5f);
 int z0=(int)floorf((b->center[2]-b->extent[2])/width+.5f);
 int z1=(int)floorf((b->center[2]+b->extent[2])/width+.5f);
 if(x1-x0>=9 || z1-z0>=9)return 0;
 for(int z=z0;z<=z1;z++)for(int x=x0;x<=x1;x++){
  const float *area=s->flight_areas[28+(x%9+9)%9+9*((z%9+9)%9)];
  if(area[0]!=x*width || area[1]!=z*width || area[2]!=width*.5f)return 0;
 }
 return 1;
}

static void refresh_ground_coverage(struct gpu_scene *s){
 for(unsigned i=0;i<s->ground_blocks;i++){
  struct river_bounds *b=&s->river_blocks[i];
  if(!b->ground_only)continue;
  b->covered=horizon_covers_bounds(s,b);
  if(b->covered)continue;
  for(int slot=0;slot<111;slot++){
   const float *area=s->flight_areas[slot];
   if(fabsf(b->center[0]-area[0])+b->extent[0]<=area[2] &&
      fabsf(b->center[2]-area[1])+b->extent[2]<=area[2]){
    b->covered=1;break;
   }
  }
 }
 s->coverage_changed=0;
}

static void river_draw_range(unsigned first,unsigned count,int indexed){
 if(indexed)glDrawElements(GL_TRIANGLES,count,GL_UNSIGNED_INT,(const void *)((size_t)first*sizeof(unsigned)));
 else glDrawArrays(GL_TRIANGLES,first,count);
}

/* A neighborhood can produce hundreds of disjoint visible runs. Submit
 * several at once without joining hidden triangles or changing draw order. */
enum { RIVER_RUNS=128 };
struct river_runs {
 GLint first[RIVER_RUNS];
 GLsizei size[RIVER_RUNS];
 unsigned n;
};
static void river_submit_runs(struct river_runs *runs,int indexed){
 if(!runs->n)return;
 if(runs->n==1)river_draw_range(runs->first[0],runs->size[0],indexed);
 else if(indexed){
  const void *offsets[RIVER_RUNS];
  for(unsigned i=0;i<runs->n;i++)offsets[i]=(const void *)((size_t)runs->first[i]*sizeof(unsigned));
  glMultiDrawElements(GL_TRIANGLES,runs->size,GL_UNSIGNED_INT,offsets,runs->n);
 }else glMultiDrawArrays(GL_TRIANGLES,runs->first,runs->size,runs->n);
 runs->n=0;
}

static int distant_ground(const struct river_frustum *view,const struct river_bounds *block){
 if(!block->ground_only)return 0;
 const float *n=view->normal[0];
 float depth=view->offset[0];
 for(int j=0;j<3;j++)depth+=n[j]*block->center[j]-fabsf(n[j])*block->extent[j];
 if(depth<=3500.f)return 0;
 /* Retain procedural runway markings all the way out to the horizon. */
 const struct gpu_scene *s=view->ground;
 for(int i=0;i<s->runway_count;i++){
  const float *r=s->runway_frames[i];
  float half=.5f*s->runway_sizes[i][0],margin=s->runway_sizes[i][1];
  if(fabsf(block->center[0]-r[0]-half*r[2])<=block->extent[0]+half*fabsf(r[2])+margin &&
     fabsf(block->center[2]-r[1]-half*r[3])<=block->extent[2]+half*fabsf(r[3])+margin)return 0;
 }
 return 1;
}

static unsigned subpixel_detail(const struct river_frustum *view,const struct river_bounds *block,float padding){
 if(!view->detail_scale || !block->detail_span)return 0;
 const float *n=view->normal[0];
 float depth=view->offset[0]-fabsf(n[1])*padding;
 for(int j=0;j<3;j++)depth+=n[j]*block->center[j]-fabsf(n[j])*block->extent[j];
 if(depth<=900.f)return 0;
 if(depth>view->detail_scale*block->detail_span)return 255;
 unsigned mask=0;
 for(unsigned i=0;i<8;i++){
  unsigned span=block->span[i];
  if(span && span<255 && depth>.5f*view->detail_scale*span)mask|=1u<<i;
 }
 return mask;
}

static void river_run(struct river_runs *runs,unsigned start,unsigned end,int indexed){
 if(start>=end)return;
 runs->first[runs->n]=start;runs->size[runs->n++]=end-start;
 if(runs->n==RIVER_RUNS)river_submit_runs(runs,indexed);
}

static unsigned river_draw_batches(const struct river_bounds *blocks,float padding,unsigned count,unsigned skip,const struct river_frustum *view,int indexed,unsigned batch){
 if(!blocks){river_draw_range(skip,count-skip,indexed);return 0;}
 struct river_runs runs;
 runs.n=0;
 unsigned skipped=0,start=skip;
 for(unsigned first=skip/batch*batch;first<count;first+=batch){
  const struct river_bounds *block=blocks+first/batch;
  if(!river_outside_view(view,block,padding) &&
     !river_masked_block(block->center,block->extent,view->photo,view->retiring_eye) &&
     (!view->ground || view->distant==distant_ground(view,block))){
   unsigned mask=block->covered?255:subpixel_detail(view,block,padding);
   if(mask!=255 && view->raster && !block->ground_only &&
      river_between_samples(view->raster,block->center,block->extent,padding))mask=255;
   if(!mask)continue;
   unsigned end=count-first<batch?count:first+batch;
   if(mask==255){
    river_run(&runs,start,first,indexed);
    start=end;
    skipped+=(end-(first<skip?skip:first))/3;
    continue;
   }
   for(unsigned part=first;part<end;part+=DETAIL_GROUP,mask>>=1){
    if(!(mask&1) || part+DETAIL_GROUP<=skip)continue;
    river_run(&runs,start,part,indexed);
    start=part+DETAIL_GROUP;
    skipped+=((start>end?end:start)-(part<skip?skip:part))/3;
   }
   continue;
  }
  river_run(&runs,start,first,indexed);
  start=first+batch;
 }
 river_run(&runs,start,count,indexed);
 river_submit_runs(&runs,indexed);
 return skipped;
}

uint64_t pocket_scene_offscreen_vehicles(void *ptr){return ((struct gpu_scene *)ptr)->offscreen_vehicles;}

uint64_t pocket_scene_skipped_ground_triangles(void *ptr){return ((struct gpu_scene *)ptr)->skipped_ground_triangles;}

struct rainier_animal {
 unsigned first,second,index,count,stride;
 float blend,x,y,z,heading,shadow,slope_x,slope_z;
};

static void river_hiker_band(float bottom,float top,float base,float rim,float r,float g,float b){
 glBegin(GL_QUAD_STRIP);
 for(int j=0;j<=8;j++){
  float a=j*.78539816f,x=cosf(a),z=sinf(a);
  float light=.78f+.16f*x-.06f*z;
  glColor3f(r*light,g*light,b*light);
  glVertex3f(x*base,bottom,z*base);glVertex3f(x*rim,top,z*rim);
 }
 glEnd();
}

#include "fleet_surface.h"
#include "quad_tree.h"
static int scene_instancing(struct gpu_scene *s){
 if(!s->draw_instances || !s->attribute_divisor){
  if(!SDL_GL_ExtensionSupported("GL_ARB_instanced_arrays"))return 0;
  s->draw_instances=SDL_GL_GetProcAddress("glDrawArraysInstanced");
  if(!s->draw_instances)s->draw_instances=SDL_GL_GetProcAddress("glDrawArraysInstancedARB");
  s->attribute_divisor=SDL_GL_GetProcAddress("glVertexAttribDivisor");
  if(!s->attribute_divisor)s->attribute_divisor=SDL_GL_GetProcAddress("glVertexAttribDivisorARB");
  if(!s->draw_instances || !s->attribute_divisor)return 0;
 }
 return 1;
}
#include "market_life.h"

/* Pilot-relative equipment pass. The central view stays open for navigation. */
static void flight_sail_vertex(int powered,float u,float chord,float puff,float light){
 float side=fabsf(u),profile=sqrtf(fmaxf(0,1-u*u));
 float depth=powered?3.7f-.55f*u*u:4.25f-1.35f*side;
 float length=powered?.26f+.95f*profile:1.45f*(1-.85f*side);
 float height=powered?2.60f-.99f*u*u:2.84f-1.24f*side;
 float camber=sinf(chord*3.14159f);
 height+=.09f*camber-(powered?.085f:.016f)*puff*camber-.10f*chord;
 float red=.86f,green=.34f,blue=.14f;
 if(chord>.72f || side>.85f){red=.12f;green=.37f;blue=.41f;}
 else if(chord>.52f){red=.91f;green=.76f;blue=.50f;}
 if(!powered){
  red=.83f;green=.85f;blue=.78f;
  if(chord<.2f){red=.91f;green=.59f;blue=.13f;}
  if(side>.72f+.13f*chord || side<.025f){red=.15f;green=.37f;blue=.39f;}
 }
 glColor3f(red*light,green*light,blue*light);
 glVertex3f(3.65f*u,height,-depth+chord*length);
}

/* Two crown prototypes. The instance stream follows each template in
 * the same buffer, with position/height and rotated radius/skirt/colour. */
uint64_t pocket_scene_crown_draws(void *ptr){return ((struct gpu_scene *)ptr)->crown_draws;}

/* Instances arrive grouped by woodland. Build conservative bounds once
 * per upload and reuse them for the front and rear cameras. */
enum { CROWN_GROUP=64 };
static void crown_bounds(struct crown_batch *batch,const float *shape,const float *sites,unsigned n){
 free(batch->bounds);
 batch->bounds=calloc((n+CROWN_GROUP-1)/CROWN_GROUP,sizeof(*batch->bounds));
 if(!batch->bounds)return; /* Still draw the full buffer under memory pressure. */
 float radius=0,height=0;
 for(unsigned i=0;i<batch->vertices;i++,shape+=7){
  radius=fmaxf(radius,hypotf(shape[0],shape[2]));
  height=fmaxf(height,fabsf(shape[1]));
 }
 for(unsigned first=0;first<n;first+=CROWN_GROUP){
  struct river_bounds *b=batch->bounds+first/CROWN_GROUP;
  float lo[3]={sites[0],sites[1],sites[2]},hi[3]={lo[0],lo[1],lo[2]};
  for(unsigned j=first;j<n && j<first+CROWN_GROUP;j++,sites+=8){
   float r=radius*hypotf(sites[4],sites[5]);
   float h=fabsf(sites[3])*fmaxf(height,fabsf(sites[6]));
   for(int a=0;a<3;a++){
    float extent=a==1?h:r;
    lo[a]=fminf(lo[a],sites[a]-extent);
    hi[a]=fmaxf(hi[a],sites[a]+extent);
   }
  }
  for(int a=0;a<3;a++){
   b->center[a]=(lo[a]+hi[a])*.5f;
   b->extent[a]=(hi[a]-lo[a])*.5f+.5f; /* wind and regional coordinate rounding */
  }
 }
}

int pocket_scene_crowns(void *ptr,const float *pine,unsigned np,const float *pines,unsigned a,
                        const float *leaf,unsigned nl,const float *leaves,unsigned b){
 struct gpu_scene *s=ptr;
 s->crowns[0].count=s->crowns[1].count=0;
 if(!a && !b)return 0;
 if(!scene_instancing(s))return 1;
 GLint saved;glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&saved);
 for(int i=0;i<2;i++){
  struct crown_batch *batch=&s->crowns[i];
  unsigned n=i?b:a,v=i?nl:np;
  if(!n)continue;
  if(n>100000 || !v || v>192 || v%3 || !(i?leaf:pine) || !(i?leaves:pines))goto fallback;
  if(!batch->buffer)glGenBuffers(1,&batch->buffer);
  glBindBuffer(GL_ARRAY_BUFFER,batch->buffer);
  GLint offset=7*v*sizeof(float),bytes=offset+8*n*sizeof(float),allocated=0;
  glBufferData(GL_ARRAY_BUFFER,bytes,NULL,GL_STATIC_DRAW);
  glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&allocated);
  if(allocated!=bytes)goto fallback;
  glBufferSubData(GL_ARRAY_BUFFER,0,offset,i?leaf:pine);
  glBufferSubData(GL_ARRAY_BUFFER,offset,bytes-offset,i?leaves:pines);
  batch->vertices=v;
  crown_bounds(batch,i?leaf:pine,i?leaves:pines,n);
 }
 glBindBuffer(GL_ARRAY_BUFFER,saved);
 s->crowns[0].count=a;s->crowns[1].count=b;
 return 0;
fallback:
 glBindBuffer(GL_ARRAY_BUFFER,saved);
 return 1;
}

static void draw_crowns(struct gpu_scene *s,const struct river_frustum *view){
 if(!s->crowns[0].count && !s->crowns[1].count)return;
 GLint pass=glGetUniformLocation(s->rainier_program,"crownPass");
 glUniform1i(pass,1);
 for(int j=6;j<=7;j++){glEnableVertexAttribArray(j);s->attribute_divisor(j,1);}
 for(int i=0;i<2;i++){
  const struct crown_batch *batch=&s->crowns[i];
  if(!batch->count)continue;
  glBindBuffer(GL_ARRAY_BUFFER,batch->buffer);
  glVertexPointer(3,GL_FLOAT,7*sizeof(float),0);
  glColorPointer(4,GL_FLOAT,7*sizeof(float),(const void *)(3*sizeof(float)));
  /* Merge adjacent visible groups so a wide view still costs one draw. */
  unsigned first=0;
  for(unsigned end=0;;end+=CROWN_GROUP){
   int last=end>=batch->count;
   if(!last && (!batch->bounds || !river_outside_view(view,batch->bounds+end/CROWN_GROUP,0)))continue;
   unsigned limit=last?batch->count:end;
   if(first<limit){
    for(int j=0;j<2;j++){
     size_t offset=(7*batch->vertices+8*first+j*4)*sizeof(float);
     glVertexAttribPointer(6+j,4,GL_FLOAT,GL_FALSE,8*sizeof(float),(const void *)offset);
    }
    s->draw_instances(GL_TRIANGLES,0,batch->vertices,limit-first);
    s->crown_draws++;
   }
   if(last)break;
   first=end+CROWN_GROUP;
  }
 }
 for(int j=6;j<=7;j++){s->attribute_divisor(j,0);glDisableVertexAttribArray(j);}
 glUniform1i(pass,0);
 glBindBuffer(GL_ARRAY_BUFFER,s->rainier_buffer);
}

/* A world-aligned light field samples the actual rendered pavement, including
 * raised decks. No second approximation of the terrain to clip at crests.
 * Channels store warm, cool and independently powered fixtures respectively. */
#define POOL_SIZE 768
#define POOL_STEP 4.f
static void pavement_lighting(struct gpu_scene *s,float east,float north,float day){
 float x=floorf(east/256.f+.5f)*256.f,z=floorf(north/256.f+.5f)*256.f;
 GLuint program=s->rainier_program;
 glActiveTexture(GL_TEXTURE9);
 int active=day<.66f && s->city_draw_count;
 /* Keep the same non-power-of-two RGB sampler through dusk and gaps
  * between city tiles. A format or filter change can recompile every
  * shader variant using this unit. Daytime needs only a tiny placeholder. */
 if(!s->pool_map){
  glGenTextures(1,&s->pool_map);glBindTexture(GL_TEXTURE_2D,s->pool_map);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
  glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
  glTexImage2D(GL_TEXTURE_2D,0,GL_RGB8,3,3,0,GL_RGB,GL_UNSIGNED_BYTE,NULL);
  glPopClientAttrib();
 }else glBindTexture(GL_TEXTURE_2D,s->pool_map);
 if(active && (s->pool_dirty || x!=s->pool_x || z!=s->pool_z || !s->pool_pixels)){
  int first=!s->pool_pixels;
  if(!s->pool_pixels)s->pool_pixels=calloc(POOL_SIZE*POOL_SIZE,3);
  if(!s->pool_pixels)active=0;
  else{
   memset(s->pool_pixels,0,POOL_SIZE*POOL_SIZE*3);
   float density=0;
   for(unsigned i=0;i<s->city_draw_count;i++){
    struct city_tile *tile=&s->city_tiles[s->city_draw_slots[i]];
    if(!tile->pool_visible)continue;
    for(unsigned j=0;j<tile->pool_count;j++){
     const struct road_pool *p=&tile->pools[j];
     float u=(p->x-x)/POOL_STEP,v=(p->z-z)/POOL_STEP,r=p->radius/POOL_STEP;
     if(fabsf(u)>POOL_SIZE/2+r || fabsf(v)>POOL_SIZE/2+r)continue;
     density+=fmaxf(0.f,1.f-(u*u+v*v)/(320.f*320.f));
     u+=POOL_SIZE/2-.5f;v+=POOL_SIZE/2-.5f;
     int left=(int)fmaxf(0,u-r),right=(int)fminf(POOL_SIZE-1,u+r);
     int bottom=(int)fmaxf(0,v-r),top=(int)fminf(POOL_SIZE-1,v+r);
     for(int b=bottom;b<=top;b++)for(int a=left;a<=right;a++){
      float fall=1.f-((u-a)*(u-a)+(v-b)*(v-b))/(r*r);
      if(fall<=0)continue;
      unsigned char *out=s->pool_pixels+3*(b*POOL_SIZE+a)+p->channel;
      *out=(unsigned char)fminf(255.f,*out+185.f*fall*fall);
     }
    }
   }
   glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
   glPixelStorei(GL_UNPACK_ROW_LENGTH,0);glPixelStorei(GL_UNPACK_ALIGNMENT,1);
   glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);glPixelStorei(GL_UNPACK_SKIP_ROWS,0);
   if(first)glTexImage2D(GL_TEXTURE_2D,0,GL_RGB8,POOL_SIZE,POOL_SIZE,0,GL_RGB,GL_UNSIGNED_BYTE,s->pool_pixels);
   else glTexSubImage2D(GL_TEXTURE_2D,0,0,0,POOL_SIZE,POOL_SIZE,GL_RGB,GL_UNSIGNED_BYTE,s->pool_pixels);
   glPopClientAttrib();
   s->pool_dirty=0;s->pool_x=x;s->pool_z=z;s->skyglow=fminf(1.f,density/620.f);
  }
 }
 glUniform4f(glGetUniformLocation(program,"poolFrame"),x,z,active?1.f/(POOL_SIZE*POOL_STEP):0.f,active?s->skyglow:0.f);
 glActiveTexture(GL_TEXTURE0);
}

/* Publish the changed slots once per neighborhood swap. All other VBOs and
 * their culling bounds remain resident. A zero count evicts a slot. */
/* Coverage is complementary so coincident walls never fight over depth.
 * Use the presentation clock, independent of accelerated trip time. */
int pocket_scene_city_fades(void){return 1;}
#define CITY_FADE_MS 360u
static float city_coverage(struct city_tile *tile,Uint32 now){
 if(!tile->fade)return 0.f;
 Uint32 elapsed=now-tile->fade_start;
 if(elapsed>=CITY_FADE_MS){
  if(tile->fade<0)return -1.f;
  tile->fade=0;return 0.f;
 }
 return tile->fade*(elapsed+1.f)/(CITY_FADE_MS+1.f);
}

static void city_bind_mesh(const struct city_tile *tile){
 size_t offset=tile->saved?tile->count*sizeof(unsigned):0;
 glBindBuffer(GL_ARRAY_BUFFER,tile->buffer);
 glVertexPointer(3,GL_FLOAT,7*sizeof(float),(const void *)offset);
 glColorPointer(4,GL_FLOAT,7*sizeof(float),(const void *)(offset+3*sizeof(float)));
}

int pocket_scene_city_tiles_sized(void *ptr,unsigned n,const unsigned *slots,const float *const *meshes,const unsigned *counts,const unsigned char *visible,unsigned capacity){
 struct gpu_scene *s=ptr;
 if(!s || capacity>CITY_TILE_CAPACITY || n>capacity || !visible || (n && (!slots || !meshes || !counts)))return SDL_SetError("Invalid regional tile update");
 if(scene_target(s,s->canvas)||SDL_RenderFlush(s->device))return -1;
 for(unsigned i=0;i<n;i++){
  unsigned slot=slots[i],count=counts[i];const float *mesh=meshes[i];
  if(slot>=capacity || count%3 || count>INT_MAX/(7*sizeof(float)) || (count && !mesh))
   return SDL_SetError("Invalid regional tile buffer");
  struct city_tile *tile=&s->city_tiles[slot];
  if(tile->pool_visible)s->pool_dirty=1;
  free(tile->pools);tile->pools=NULL;tile->pool_count=0;tile->pool_visible=0;
  if(!count){
   glDeleteBuffers(1,&tile->buffer);free(tile->bounds);memset(tile,0,sizeof *tile);continue;
  }
  if(!tile->buffer)glGenBuffers(1,&tile->buffer);
  glBindBuffer(GL_ARRAY_BUFFER,tile->buffer);
  unsigned total=count;
  /* Glass and distant light sprites share the transparent tail of the tile. */
  tile->fade=0;tile->panes=0;tile->lights=0;
  unsigned pools=0;
  while(count && (mesh[(count-1)*7+6]==.351f || mesh[(count-1)*7+6]==.352f)){
   count-=3;tile->lights+=3;pools+=mesh[count*7+6]==.352f;
  }
  if(pools){
   tile->pools=malloc(pools*sizeof(*tile->pools));
   if(!tile->pools){glBindBuffer(GL_ARRAY_BUFFER,0);return SDL_OutOfMemory();}
   for(unsigned j=count;j<count+tile->lights;j+=3){
    const float *p=mesh+j*7;
    if(p[6]!=.352f || !(p[3]<0 && p[3]>=-29.f))continue;
    tile->pools[tile->pool_count++]=(struct road_pool){p[0],p[2],-p[3],p[5]>.99f?2:p[5]>.85f?0:1};
   }
  }
  while(count && mesh[(count-1)*7+6]==.298f){count-=3;tile->panes+=3;}
  unsigned *packed=river_pack_city(mesh,count,total,&tile->saved);
  GLint bytes=(total-tile->saved)*7*sizeof(float)+(tile->saved?count*sizeof(unsigned):0),allocated=0;
  glBufferData(GL_ARRAY_BUFFER,bytes,packed?(const void *)packed:mesh,GL_STATIC_DRAW);
  free(packed);
  glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&allocated);
  if(allocated!=bytes){glBindBuffer(GL_ARRAY_BUFFER,0);return SDL_SetError("Could not allocate regional tile buffer");}
  river_bounds_build(&tile->bounds,mesh,count,CITY_BATCH);
  tile->extent=river_mesh_bounds(tile->bounds,mesh,count,tile->panes+tile->lights,CITY_BATCH);tile->count=count;
 }
 s->city_draw_count=0;
 Uint32 now=s->city_clock;
 for(unsigned slot=0;slot<capacity;slot++){
  struct city_tile *tile=&s->city_tiles[slot];
  unsigned state=visible[slot];
  int lit=tile->pool_count && (state==1 || state==2);
  if(lit!=tile->pool_visible){s->pool_dirty=1;tile->pool_visible=lit;}
  if(!state){tile->fade=0;continue;}
  if(state==4 && (tile->fade>=0 || now-tile->fade_start>=CITY_FADE_MS))continue;
  if(state==2 || state==3){
   int direction=state==2?1:-1;
   Uint32 elapsed=now-tile->fade_start;
   tile->fade_start=now-(tile->fade==-direction && elapsed<CITY_FADE_MS?CITY_FADE_MS-elapsed:0);
   tile->fade=direction;
  }else if(state==1 && tile->fade<0)tile->fade=0;
  s->city_draw_slots[s->city_draw_count++]=slot;
 }
 glBindBuffer(GL_ARRAY_BUFFER,0);
 return 0;
}

int pocket_scene_city_tiles(void *ptr,unsigned n,const unsigned *slots,const float *const *meshes,const unsigned *counts,const unsigned char *visible){
 return pocket_scene_city_tiles_sized(ptr,n,slots,meshes,counts,visible,98);
}

/* CPU elevation visits fine, medium, local, landmark, then horizon tiles. */
static int flight_priority(int slot){return slot>=109?-slot:slot;}

/* Both views see only part of the survey. Clip the original
 * strips in both dimensions, retaining the complete height range of
 * the tile so ridges cannot disappear behind a low corner. */
static void draw_survey_grid(const struct river_frustum *view,const struct river_bounds *bounds,
                             const struct flight_grid_cut *grid,unsigned columns,unsigned rows){
 GLsizei counts[FLIGHT_GRID_MAX];
 const void *offsets[FLIGHT_GRID_MAX];
 /* Plane clipping needs no column sweeps. Narrower bands save work
  * along oblique edges without adding draw calls. */
 enum { STRIP_ROWS=2 };
 unsigned n=0,span=0,previous_end=0;
 for(unsigned row=0;row<rows-1;row+=STRIP_ROWS){
  unsigned next=row+STRIP_ROWS<rows-1?row+STRIP_ROWS:rows-1;
  unsigned left,right;
  if(!river_grid_columns(view->normal,view->offset,grid->x,columns,bounds->center[1],bounds->extent[1],
                         grid->z[row],grid->z[next],&left,&right))continue;
  /* Cut rows may have several disjoint runs. Clip each independently
   * and start on an even index to preserve the winding and diagonal. */
  unsigned first=row,end=next;
  if(grid->count){
   while(span<grid->count && grid->spans[span].row<row)span++;
   first=span;
   while(span<grid->count && grid->spans[span].row<next)span++;
   end=span;
  }
  for(unsigned i=first;i<end;i++){
   unsigned z=i,l=left,r=right;
   if(grid->count){
    const struct river_span *part=grid->spans+i;
    z=part->row;
    if(l<part->left)l=part->left;
    if(r>part->right)r=part->right;
    if(l>=r)continue;
   }
   unsigned start=z*(2*columns+2)+2*l,length=2*(r-l+1);
   /* Only bridge the two degenerate indices at a row boundary.
    * A gap inside a row belongs to a different survey. */
   if(n && !l && start==previous_end+2)counts[n-1]+=2+length;
   else{
    offsets[n]=(const void *)((size_t)start*sizeof(GLushort));
    counts[n++]=length;
   }
   previous_end=start+length;
   if(view->probe){view->probe->grid_triangles+=2*(r-l);view->probe->grid_rows++;}
   if(n==FLIGHT_GRID_MAX){
    glMultiDrawElements(GL_TRIANGLE_STRIP,counts,GL_UNSIGNED_SHORT,offsets,n);
    n=0;
   }
  }
 }
 if(n)glMultiDrawElements(GL_TRIANGLE_STRIP,counts,GL_UNSIGNED_SHORT,offsets,n);
}

static void flight_area_changed(struct gpu_scene *s,int slot){
 const float *area=s->flight_areas[slot];
 s->coverage_changed=1;
 s->areas_dirty=3; /* Main and distant programs can draw on different frames. */
 for(int i=0;i<111;i++){
  const float *other=s->flight_areas[i];
  if(flight_priority(i)>flight_priority(slot) && s->flight_count[i] &&
     fabsf(area[0]-other[0])<area[2]+other[2] && fabsf(area[1]-other[1])<area[2]+other[2])
   s->flight_cuts[i].dirty=1;
 }
}

/* Build strips only for uncovered cells. Boundary cells keep the original
 * triangles so the shader can clip at the exact edge of the finer surface. */
static void flight_cut_grid(struct gpu_scene *s,int slot){
 struct flight_grid_cut *cut=&s->flight_cuts[slot];
 int columns=s->flight_columns[slot],rows=s->flight_rows[slot];
 free(cut->spans);cut->spans=NULL;
 cut->covered=cut->count=0;cut->dirty=cut->overlaps=0;
 unsigned char hidden[(FLIGHT_GRID_MAX-1)*(FLIGHT_GRID_MAX-1)]={0};
 const float *tile=s->flight_areas[slot];
 unsigned nblocks=(s->flight_count[slot]+RIVER_BATCH-1)/RIVER_BATCH;
 if(cut->blocks)for(unsigned k=0;k<nblocks;k++)cut->blocks[k].covered=0;
 for(int i=0;i<111;i++){
  if(!s->flight_count[i] || flight_priority(i)>=flight_priority(slot))continue;
  const float *a=s->flight_areas[i];
  if(fabsf(tile[0]-a[0])>=tile[2]+a[2] || fabsf(tile[1]-a[1])>=tile[2]+a[2])continue;
  cut->overlaps=1;
  if(!columns){
   if(!cut->blocks)return;
   for(unsigned k=0;k<nblocks;k++){
    struct river_bounds *b=cut->blocks+k;
    if(fabsf(b->center[0]-a[0])+b->extent[0]<=a[2] &&
       fabsf(b->center[2]-a[1])+b->extent[2]<=a[2])b->covered=1;
   }
   continue;
  }
  int left=0,right=columns-1;
  while(left<right && cut->x[left]<a[0]-a[2])left++;
  while(right>left && cut->x[right]>a[0]+a[2])right--;
  if(right==left)continue;
  for(int z=0;z<rows-1;z++)
   if(cut->z[z]>=a[1]-a[2] && cut->z[z+1]<=a[1]+a[2])memset(hidden+z*(columns-1)+left,1,right-left);
 }
 if(columns && cut->overlaps)
  cut->spans=river_grid_spans(hidden,columns,rows,&cut->count,&cut->covered);
}

uint64_t pocket_scene_skipped_photo_triangles(void *ptr){return ((struct gpu_scene *)ptr)->skipped_photo_triangles;}

int pocket_scene_drop_flight_photo(void *ptr,unsigned slot){
 struct gpu_scene *s=ptr;
 if(!s||slot>=111||scene_target(s,s->canvas)||SDL_RenderFlush(s->device))return -1;
 glDeleteTextures(1,&s->flight_photo[slot]);glDeleteBuffers(1,&s->flight_mesh[slot]);
 s->flight_photo[slot]=s->flight_mesh[slot]=s->flight_count[slot]=0;
 flight_area_changed(s,slot);
 free(s->flight_cuts[slot].spans);s->flight_cuts[slot].spans=NULL;
 free(s->flight_cuts[slot].blocks);s->flight_cuts[slot].blocks=NULL;
 s->flight_areas[slot][2]=0;
 if(slot>=109){s->survey_window[slot-109][2]=0;s->survey_extent[slot-109]=0;}
 return 0;
}
static void flight_filter(void){
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR_MIPMAP_LINEAR);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
#ifdef GL_TEXTURE_MAX_ANISOTROPY_EXT
 if(SDL_GL_ExtensionSupported("GL_EXT_texture_filter_anisotropic")){
  GLfloat limit;glGetFloatv(GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT,&limit);
  glTexParameterf(GL_TEXTURE_2D,GL_TEXTURE_MAX_ANISOTROPY_EXT,fminf(8.f,limit));
 }
#endif
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
}

/* Upload a bounded slice on the context thread. The occupied terrain keeps
 * its complete texture until the mesh and CPU survey can change together. */
static struct photo_upload *photo_upload_for(struct gpu_scene *s,unsigned slot){
 /* One local image and one horizon image or a paired medium/fine survey. */
 return &s->photo_staging[slot<25?0:slot<109?1:slot-107];
}

struct photo_slice {unsigned level,side,first,rows;const unsigned char *rgb;};

/* Submit the mip tail with one context handoff. Validate the entire batch
 * before replacing a partially uploaded texture or touching GL state. */
int pocket_scene_photo_slices(void *ptr,unsigned slot,unsigned count,const struct photo_slice *parts){
 struct gpu_scene *s=ptr;
 if(!s || slot>=111 || !parts || !count || count>12)return SDL_SetError("Invalid terrain image batch");
 struct photo_upload *stage=photo_upload_for(s,slot),next=*stage;
 int start=!parts->level && !parts->first;
 if(start)next=(struct photo_upload){.slot=slot,.size=parts->side};
 for(unsigned i=0;i<count;i++){
  const struct photo_slice *p=parts+i;
  if(!p->rgb || !p->side || p->side>2048 || !p->rows || p->first>=p->side || p->rows>p->side-p->first || p->level>11)
   return SDL_SetError("Invalid terrain image slice");
  if((!start && !next.texture) || slot!=next.slot || p->level!=next.level ||
     p->first!=next.row || p->side!=(next.size>>p->level))
   return SDL_SetError("Out of order terrain image slice");
  next.row+=p->rows;
  if(next.row==p->side){next.row=0;next.level++;}
 }
 if(scene_target(s,s->canvas)||SDL_RenderFlush(s->device))return -1;
 if(start){
  glGenTextures(1,&next.texture);
  if(!next.texture)return SDL_SetError("Cannot allocate terrain image");
  glDeleteTextures(1,&stage->texture);
 }
 glPushAttrib(GL_TEXTURE_BIT);glActiveTexture(GL_TEXTURE1);
 glBindTexture(GL_TEXTURE_2D,next.texture);
 glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
 glPixelStorei(GL_UNPACK_ALIGNMENT,1);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
 glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);glPixelStorei(GL_UNPACK_SKIP_ROWS,0);
 for(unsigned i=0;i<count;i++){
  const struct photo_slice *p=parts+i;
  unsigned side=p->side;
  if(!p->first)glTexImage2D(GL_TEXTURE_2D,p->level,GL_RGB,side,side,0,GL_RGB,GL_UNSIGNED_BYTE,p->rows==side?p->rgb:NULL);
  if(p->rows<side)glTexSubImage2D(GL_TEXTURE_2D,p->level,0,p->first,side,p->rows,GL_RGB,GL_UNSIGNED_BYTE,p->rgb+p->first*side*3);
 }
 glPopClientAttrib();glPopAttrib();
 *stage=next;
 return 0;
}

int pocket_scene_photo_slice(void *ptr,unsigned slot,unsigned level,unsigned side,unsigned first,unsigned rows,const unsigned char *rgb){
 const struct photo_slice part={level,side,first,rows,rgb};
 return pocket_scene_photo_slices(ptr,slot,1,&part);
}

int pocket_scene_flight_photo(void *ptr,unsigned slot,unsigned pixels,const unsigned char *rgb,float x,float z,float width,const float *mesh,unsigned count,unsigned columns,unsigned rows){
 struct gpu_scene *s=ptr;
 /* An adaptive photo can contain the indexed lowland TIN expanded into
  * triangles, plus parent-grid cells outside the lowland perimeter. A planar
  * triangulation has fewer than two faces per source vertex (16-bit indices). */
 unsigned grid_limit=(128*128+4*128)*6;
 unsigned limit=columns?grid_limit:grid_limit+6u*(UINT16_MAX+1u);
 if(!s||slot>=111)return SDL_SetError("Invalid flight photo slot");
 struct photo_upload *stage=photo_upload_for(s,slot);
 if(!mesh||!count||count>limit||
    (!rgb && (stage->slot!=slot || !stage->texture || stage->size!=pixels || (pixels>>stage->level)))||
    (pixels!=512 && pixels!=1024 && pixels!=2048))
  return SDL_SetError("Invalid flight photo tile %u (%u pixels, %u vertices)",slot,pixels,count);
 if(columns || rows){
  if(columns<2 || columns>FLIGHT_GRID_MAX || rows<2 || rows>(columns>129?FLIGHT_GRID_MAX:129) ||
     count<columns*rows || (count-columns*rows)%3)
   return SDL_SetError("Invalid flight terrain grid %u x %u (%u vertices)",columns,rows,count);
 }else if(count%3)return SDL_SetError("Incomplete flight terrain triangle");
 if(scene_target(s,s->canvas)||SDL_RenderFlush(s->device))return -1;
 if(columns && !s->grid_indices[columns]){
  /* Keep the original cell diagonal and winding. Two connector indices
   * between adjacent rows produce only degenerate triangles. */
  unsigned max_rows=columns>129?FLIGHT_GRID_MAX:129;
  GLushort *indices=malloc((2*columns+2)*(max_rows-1)*sizeof(*indices));
  if(!indices)return SDL_OutOfMemory();
  unsigned n=0;
  for(unsigned z=0;z<max_rows-1;z++){
   unsigned start=z*columns;
   for(unsigned x=0;x<columns;x++){
    indices[n++]=start+x;
    indices[n++]=start+x+columns;
   }
   indices[n++]=start+2*columns-1;
   indices[n++]=start+columns;
  }
  GLint bound;glGetIntegerv(GL_ELEMENT_ARRAY_BUFFER_BINDING,&bound);
  glGenBuffers(1,&s->grid_indices[columns]);glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,s->grid_indices[columns]);
  glBufferData(GL_ELEMENT_ARRAY_BUFFER,n*sizeof(*indices),indices,GL_STATIC_DRAW);
  GLint bytes=0;glGetBufferParameteriv(GL_ELEMENT_ARRAY_BUFFER,GL_BUFFER_SIZE,&bytes);
  glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,(GLuint)bound);free(indices);
  if(bytes!=(GLint)(n*sizeof(*indices))){
   glDeleteBuffers(1,&s->grid_indices[columns]);s->grid_indices[columns]=0;
   return SDL_SetError("Insufficient graphics memory for flight terrain indices");
  }
 }
 glPushAttrib(GL_TEXTURE_BIT);glActiveTexture(GL_TEXTURE1);
 glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
 glPixelStorei(GL_UNPACK_ALIGNMENT,1);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
 glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);glPixelStorei(GL_UNPACK_SKIP_ROWS,0);
 if(!rgb){
  glDeleteTextures(1,&s->flight_photo[slot]);
  s->flight_photo[slot]=stage->texture;stage->texture=0;
 }
 if(!s->flight_photo[slot])glGenTextures(1,&s->flight_photo[slot]);
 glBindTexture(GL_TEXTURE_2D,s->flight_photo[slot]);
 if(rgb){glTexImage2D(GL_TEXTURE_2D,0,GL_RGB,pixels,pixels,0,GL_RGB,GL_UNSIGNED_BYTE,rgb);glGenerateMipmap(GL_TEXTURE_2D);}
 flight_filter();
 glPopClientAttrib();glPopAttrib();
 GLint previous;glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&previous);
 if(!s->flight_mesh[slot])glGenBuffers(1,&s->flight_mesh[slot]);
 glBindBuffer(GL_ARRAY_BUFFER,s->flight_mesh[slot]);
 glBufferData(GL_ARRAY_BUFFER,count*7*sizeof(float),mesh,GL_STATIC_DRAW);
 glBindBuffer(GL_ARRAY_BUFFER,(GLuint)previous);
 s->flight_columns[slot]=columns;
 s->flight_rows[slot]=rows;
 s->flight_count[slot]=(GLsizei)count;
 struct flight_grid_cut *cut=&s->flight_cuts[slot];
 if(columns){free(cut->blocks);cut->blocks=NULL;}
 else river_bounds_build(&cut->blocks,mesh,count,RIVER_BATCH);
 s->flight_bounds[slot]=river_mesh_bounds(cut->blocks,mesh,count,0,RIVER_BATCH);
 cut->dirty=1;
 for(unsigned i=0;i<columns;i++)cut->x[i]=mesh[7*i];
 for(unsigned j=0;j<rows;j++)cut->z[j]=mesh[7*j*columns+2];
 int moved=s->flight_areas[slot][0]!=x || s->flight_areas[slot][1]!=z || s->flight_areas[slot][2]!=width*.5f;
 if(moved)flight_area_changed(s,slot);
 s->flight_areas[slot][0]=x;s->flight_areas[slot][1]=z;s->flight_areas[slot][2]=width*.5f;
 if(moved)flight_area_changed(s,slot);
 return 0;
}
static int upload_surface(GLuint *texture,const unsigned char *pixels,unsigned bytes){
 if(!pixels||bytes!=512u*512u*4u)return -1;
 if(*texture)return 0;
 glPushAttrib(GL_TEXTURE_BIT);glActiveTexture(GL_TEXTURE2);
 glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
 glPixelStorei(GL_UNPACK_ALIGNMENT,1);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
 glPixelStorei(GL_UNPACK_SKIP_ROWS,0);glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);
 glGenTextures(1,texture);glBindTexture(GL_TEXTURE_2D,*texture);
 glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,512,512,0,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
 glGenerateMipmap(GL_TEXTURE_2D);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR_MIPMAP_LINEAR);
 GLint w;glGetTexLevelParameteriv(GL_TEXTURE_2D,0,GL_TEXTURE_WIDTH,&w);
 glPopClientAttrib();glPopAttrib();
 if(w!=512){glDeleteTextures(1,texture);*texture=0;return -1;}
 return 0;
}
/* Local coordinates move with the carrier. Only a change of contents
   needs an upload, independent of the much larger store mesh. */
int pocket_scene_cart_load(void *ptr,const float *vertices,unsigned bytes,unsigned solid,unsigned identity){
 struct gpu_scene *s=ptr;
 unsigned count=bytes/(8*sizeof(float));
 if(!s || bytes%(32*sizeof(float)) || count>4096 || solid>count || solid%4 || (count && !vertices))return -1;
 if(count){
  glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);
  if(!s->cart_buffer)glGenBuffers(1,&s->cart_buffer);
  glBindBuffer(GL_ARRAY_BUFFER,s->cart_buffer);
  glBufferData(GL_ARRAY_BUFFER,bytes,vertices,GL_DYNAMIC_DRAW);
  GLint size=0;glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&size);
  glPopClientAttrib();
  if(size!=(GLint)bytes)return -1;
 }
 s->cart_solid=solid;s->cart_count=count;s->cart_seed=identity&32767u;
 return 0;
}
int pocket_scene_product_tags(void *ptr,const unsigned char *pixels,unsigned bytes){
 struct gpu_scene *s=ptr;
 return s?upload_surface(&s->product_tags,pixels,bytes):-1;
}
int pocket_scene_market_materials(void *ptr,const unsigned char *pixels,unsigned bytes){
 struct gpu_scene *s=ptr;
 return s?upload_surface(&s->market_materials,pixels,bytes):-1;
}
int pocket_scene_ground_map(void *ptr,unsigned slot,const unsigned char *pixels,unsigned bytes){
 struct gpu_scene *s=ptr;
 return s && slot<2?upload_surface(&s->ground_maps[slot],pixels,bytes):-1;
}
int pocket_scene_sound_water(void *ptr,const unsigned char *pixels,unsigned bytes){
 struct gpu_scene *s=ptr;
 if(!s||!pixels||bytes!=4096u*4096u)return -1;
 if(s->sound_water)return 0;
 glPushAttrib(GL_TEXTURE_BIT);glActiveTexture(GL_TEXTURE3);
 glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
 glPixelStorei(GL_UNPACK_ALIGNMENT,1);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
 glPixelStorei(GL_UNPACK_SKIP_ROWS,0);glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);
 glGenTextures(1,&s->sound_water);glBindTexture(GL_TEXTURE_2D,s->sound_water);
 glTexImage2D(GL_TEXTURE_2D,0,GL_LUMINANCE8_ALPHA8,2048,4096,0,GL_LUMINANCE_ALPHA,GL_UNSIGNED_BYTE,pixels);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
 GLint w;glGetTexLevelParameteriv(GL_TEXTURE_2D,0,GL_TEXTURE_WIDTH,&w);
 glPopClientAttrib();glPopAttrib();
 if(w!=2048){glDeleteTextures(1,&s->sound_water);s->sound_water=0;return -1;}
 /* The baker stores one tidal bit per 8192 m draw block in tile zero. */
 const unsigned char *columns=pixels+(1u<<21);
 for(unsigned row=0;row<16;row++)
  s->sea_columns[row]=columns[2*row] | ((unsigned)columns[2*row+1]<<8);
 return 0;
}
/* One prepared surface supplies both the regional pass and any overlapping photos. */
int pocket_scene_roadbed(void *ptr,const float *mesh,unsigned count,float x,float z,float half){
 struct gpu_scene *s=ptr;
 if(!s || count%3 || count>3000000u || (count && (!mesh || half<=0)))return SDL_SetError("Invalid roadbed mesh");
 s->roadbed_count=0;s->roadbed_area[2]=0;
 glDeleteBuffers(1,&s->roadbed_buffer);s->roadbed_buffer=0;
 free(s->roadbed_blocks);s->roadbed_blocks=NULL;
 if(!count)return 0;
 GLint previous,bytes;
 glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&previous);
 glGenBuffers(1,&s->roadbed_buffer);glBindBuffer(GL_ARRAY_BUFFER,s->roadbed_buffer);
 glBufferData(GL_ARRAY_BUFFER,count*7*sizeof(float),mesh,GL_STATIC_DRAW);
 glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&bytes);
 glBindBuffer(GL_ARRAY_BUFFER,(GLuint)previous);
 if(bytes!=(GLint)(count*7*sizeof(float)))return SDL_SetError("Insufficient graphics memory for baked roadbed");
 s->roadbed_count=count;s->roadbed_area[0]=x;s->roadbed_area[1]=z;s->roadbed_area[2]=half;
 river_bounds_build(&s->roadbed_blocks,mesh,count,RIVER_BATCH);
 s->roadbed_bounds=river_mesh_bounds(s->roadbed_blocks,mesh,count,0,RIVER_BATCH);
 return 0;
}
static void river_draw_roadbed(struct gpu_scene *s,const struct river_frustum *view,GLint uniform,int pass){
 glUniform1i(uniform,pass);
 glBindBuffer(GL_ARRAY_BUFFER,s->roadbed_buffer);
 glVertexPointer(3,GL_FLOAT,7*sizeof(float),0);
 glColorPointer(4,GL_FLOAT,7*sizeof(float),(const void *)(3*sizeof(float)));
 river_draw_batches(s->roadbed_blocks,0,s->roadbed_count,0,view,0,RIVER_BATCH);
 glUniform1i(uniform,0);
}
int pocket_scene_survey_delta(void *ptr,unsigned slot,const float *delta){
 struct gpu_scene *s=ptr;
 if(!s || slot<109 || slot>110)return -1;
 unsigned i=slot-109;
 s->survey_window[i][2]=0;s->survey_extent[i]=0;
 if(!delta)return 0;
 unsigned samples=s->flight_columns[slot];
 if(samples<2 || samples!=s->flight_rows[slot])return SDL_SetError("Invalid survey correction grid");
 glPushAttrib(GL_TEXTURE_BIT);glActiveTexture(GL_TEXTURE6);
 glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
 glPixelStorei(GL_UNPACK_ALIGNMENT,4);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
 glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);glPixelStorei(GL_UNPACK_SKIP_ROWS,0);
 if(!s->survey_delta[i])glGenTextures(1,&s->survey_delta[i]);
 glBindTexture(GL_TEXTURE_2D,s->survey_delta[i]);
 glTexImage2D(GL_TEXTURE_2D,0,GL_LUMINANCE32F_ARB,samples,samples,0,GL_LUMINANCE,GL_FLOAT,delta);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
 glPopClientAttrib();glPopAttrib();
 memcpy(s->survey_window[i],s->flight_areas[slot],sizeof(s->survey_window[i]));
 for(unsigned k=0;k<samples*samples;k++)s->survey_extent[i]=fmaxf(s->survey_extent[i],fabsf(delta[k]));
 return 0;
}

int pocket_scene_excavations(void *ptr,const float *frames,int count){
 struct gpu_scene *s=ptr;
 if(!s || count<0 || count>32 || (count && !frames))return SDL_SetError("Invalid excavation list");
 s->excavation_count=count;
 if(count)memcpy(s->excavations,frames,(size_t)count*sizeof(s->excavations[0]));
 return 0;
}

int pocket_scene_openings(void *ptr,const float *frames,const float *sections,const float *widths,int count){
 struct gpu_scene *s=ptr;
 if(!s || count<0 || count>48 || (count && (!frames || !sections || !widths)))return -1;
 s->opening_count=count;
 if(!count)return 0;
 memcpy(s->opening_frames,frames,(size_t)count*sizeof(s->opening_frames[0]));
 memcpy(s->opening_sections,sections,(size_t)count*sizeof(s->opening_sections[0]));
 memcpy(s->opening_widths,widths,(size_t)count*sizeof(s->opening_widths[0]));
 float *bounds=s->opening_bounds;
 bounds[0]=bounds[1]=INFINITY;bounds[2]=bounds[3]=-INFINITY;
 for(int i=0;i<count;i++){
  const float *f=frames+4*i,*p=sections+4*i,*w=widths+4*i;
  float half=fmaxf(fmaxf(w[0],w[1]),fmaxf(w[2],w[3]));
  for(int j=0;j<2;j++){
   float end=f[j]+f[2+j]*p[0];
   bounds[j]=fminf(bounds[j],fminf(f[j],end)-half-.2f);
   bounds[j+2]=fmaxf(bounds[j+2],fmaxf(f[j],end)+half+.2f);
  }
 }
 return 0;
}

int pocket_scene_runways(void *ptr,const float *frames,const float *sizes,int count){
 struct gpu_scene *s=ptr;
 if(!s || count<0 || count>8 || (count && (!frames || !sizes)))return -1;
 s->runway_count=count;
 if(count){
  memcpy(s->runway_frames,frames,(size_t)count*sizeof(s->runway_frames[0]));
  memcpy(s->runway_sizes,sizes,(size_t)count*sizeof(s->runway_sizes[0]));
 }
 return 0;
}
void pocket_scene_market_lights(void *ptr,const float *lamps,int glow){
 struct gpu_scene *s=ptr;
 if(lamps)memcpy(s->market_lamps,lamps,sizeof(s->market_lamps));
 s->market_glow=glow;
}

int pocket_scene_vehicle_mesh(void *ptr,unsigned slot,const unsigned *groups,const float *mesh,unsigned count){
 struct gpu_scene *s=ptr;
 if(!s||slot>=sizeof(s->vehicle_mesh)/sizeof(*s->vehicle_mesh)||!mesh||!groups||!count||count>300000)return -1;
 if(s->vehicle_mesh[slot])return 0;
 unsigned total=0;
 for(int i=0;i<29;i++){if(groups[i]>count-total)return -1;total+=groups[i];}
 if(total!=count||scene_target(s,s->canvas)||SDL_RenderFlush(s->device))return -1;
 /* Attach the axle to whole wheel triangles at upload. Keep the original
  * material batches so rolling a fleet adds no geometry uploads or draws. */
 float *vertices=malloc(count*8*sizeof(float));
 if(!vertices)return -1;
 const struct wheel_layout *layout=&fleet_wheels[slot];
 unsigned first=0;
 for(unsigned m=0;m<29;m++){
  if(groups[m]%3){free(vertices);return -1;}
  /* Fit the near-field light spread once to the actual lens material. */
  if((m==13 || m==14) && groups[m]){
   float lo=10.f,hi=0.f,y=0.f,z=0.f;
   for(unsigned i=first;i<first+groups[m];i++){
    const float *v=mesh+i*6;
    lo=fminf(lo,fabsf(v[0]));hi=fmaxf(hi,fabsf(v[0]));
    y+=v[1];z=fmaxf(z,fabsf(v[2]));
   }
   float *lens=s->lens[slot][m-13];
   lens[0]=(lo+hi)*.5f;lens[1]=y/groups[m];lens[2]=z;lens[3]=(hi-lo)*.5f;
  }
  for(unsigned i=first;i<first+groups[m];i+=3){
   const float *tri=mesh+i*6;
   int axle=wheel_triangle(slot,m,tri);
   for(unsigned j=0;j<3;j++){
    float *dst=vertices+(i+j)*8;
    memcpy(dst,tri+j*6,6*sizeof(float));
    dst[6]=axle<0?0.f:layout->radius;
    dst[7]=axle<0?0.f:layout->axle[axle];
   }
  }
  first+=groups[m];
 }
 GLint previous,size;
 glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&previous);
 glGenBuffers(1,&s->vehicle_mesh[slot]);glBindBuffer(GL_ARRAY_BUFFER,s->vehicle_mesh[slot]);
 glBufferData(GL_ARRAY_BUFFER,count*8*sizeof(float),vertices,GL_STATIC_DRAW);
 free(vertices);
 glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&size);
 glBindBuffer(GL_ARRAY_BUFFER,(GLuint)previous);
 if(size!=(GLint)(count*8*sizeof(float))){
  glDeleteBuffers(1,&s->vehicle_mesh[slot]);s->vehicle_mesh[slot]=0;return -1;
 }
 memcpy(s->vehicle_groups[slot],groups,sizeof(s->vehicle_groups[slot]));
 return 0;
}

int pocket_scene_coupe(void *ptr,const unsigned *groups,const float *mesh,unsigned count){
 return pocket_scene_vehicle_mesh(ptr,0,groups,mesh,count);
}

int pocket_scene_snack(void *ptr,unsigned slot,const float *mesh,unsigned count){
 struct gpu_scene *s=ptr;
 if(!s||slot>1||!mesh||!count||count>100000)return -1;
 if(s->snack_mesh[slot])return 0;
 if(scene_target(s,s->canvas)||SDL_RenderFlush(s->device))return -1;
 GLint previous,size;
 glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&previous);
 glGenBuffers(1,&s->snack_mesh[slot]);glBindBuffer(GL_ARRAY_BUFFER,s->snack_mesh[slot]);
 glBufferData(GL_ARRAY_BUFFER,count*6*sizeof(float),mesh,GL_STATIC_DRAW);
 glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&size);
 glBindBuffer(GL_ARRAY_BUFFER,(GLuint)previous);
 if(size!=(GLint)(count*6*sizeof(float))){
  glDeleteBuffers(1,&s->snack_mesh[slot]);s->snack_mesh[slot]=0;
  return SDL_SetError("Could not upload market item");
 }
 s->snack_count[slot]=(GLsizei)count;
 return 0;
}

int pocket_scene_cockpit(void *ptr,const unsigned char *pixels,float speed,float altitude){
 struct gpu_scene *s=ptr;
 if(!s)return -1;
 s->cockpit_speed=speed;s->cockpit_altitude=altitude;
 if(s->cockpit_panel && !pixels)return 0;
 if(!pixels || scene_target(s,s->canvas) || SDL_RenderFlush(s->device))return -1;
 glPushAttrib(GL_TEXTURE_BIT);glActiveTexture(GL_TEXTURE0);
 glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);
 glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);glPixelStorei(GL_UNPACK_ALIGNMENT,1);
 glPixelStorei(GL_UNPACK_ROW_LENGTH,0);glPixelStorei(GL_UNPACK_SKIP_ROWS,0);glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);
 if(!s->cockpit_panel)glGenTextures(1,&s->cockpit_panel);
 glBindTexture(GL_TEXTURE_2D,s->cockpit_panel);
 glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,1000,244,0,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
 glGenerateMipmap(GL_TEXTURE_2D);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR_MIPMAP_LINEAR);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
 GLint width;glGetTexLevelParameteriv(GL_TEXTURE_2D,0,GL_TEXTURE_WIDTH,&width);
 glPopClientAttrib();glPopAttrib();
 if(width!=1000){glDeleteTextures(1,&s->cockpit_panel);s->cockpit_panel=0;return SDL_SetError("Cockpit texture upload failed");}
 s->cockpit_opaque_rows=river_opaque_rows(pixels,1000,244);
 return 0;
}

static void dial_hand(float x,float angle,float reach,float half_width){
 glPushMatrix();glTranslatef(x,146,0);glRotatef(angle,0,0,1);
 glBegin(GL_TRIANGLE_FAN);
 glColor3f(.92f,.89f,.76f);glVertex2f(0,-reach);glVertex2f(half_width,0);
 glVertex2f(half_width*.62f,10);glVertex2f(-half_width*.62f,10);glVertex2f(-half_width,0);
 glEnd();glPopMatrix();
}

void pocket_scene_cockpit_look(void *ptr,float yaw,float pitch){
 struct gpu_scene *s=ptr;
 s->cockpit_look_yaw=yaw;s->cockpit_look_pitch=pitch;
}

static float instrument_scale(int jet,int w,int h){
 return jet?fminf(w/860.f,h/1060.f):fminf(w/815.f,h/610.f);
}

static void instrument_panel(struct gpu_scene *s,const float *flight,int w,int h){
 glMatrixMode(GL_PROJECTION);glLoadIdentity();glOrtho(0,w,0,h,-1,1);
 glMatrixMode(GL_MODELVIEW);glLoadIdentity();
 int jet=flight[0]==9.f;
 float scale=instrument_scale(jet,w,h);
 float edge=w/(2.f*scale);
 glTranslatef(w*(.5f-.62f*tanf(s->cockpit_look_yaw)),h-w*.62f*tanf(s->cockpit_look_pitch),0);glScalef(scale,scale,1);glTranslatef(-500,-244,0);
 glUseProgram(0);glDisable(GL_DEPTH_TEST);glActiveTexture(GL_TEXTURE0);
 /* Enamel engine cover viewed over the padded glare shield. Its far end
    is narrower and higher in the windshield than the near shoulders. */
 glDisable(GL_TEXTURE_2D);glDisable(GL_BLEND);
 if(!jet){
  glBegin(GL_QUAD_STRIP);
  for(int i=0;i<=48;i++){
   float a=i*3.141593f/48.f,side=cosf(a),crown=sinf(a);
   float light=.51f+.24f*crown+.11f*side;
   glColor3f(light*.90f,light*.94f,light);glVertex2f(500+125*side,-2-17*crown);
   glColor3f(light*.69f,light*.74f,light*.77f);glVertex2f(500+320*side,44-20*crown);
  }
  glEnd();
 }
 glBindTexture(GL_TEXTURE_2D,s->cockpit_panel);glEnable(GL_TEXTURE_2D);
 glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glColor4f(1,1,1,1);
 float ends[4]={fminf(0,500-edge),0,1000,fmaxf(1000,500+edge)};
 glBegin(GL_QUAD_STRIP);
 for(int i=0;i<4;i++){
  float u=i<2?.0005f:.9995f;
  glTexCoord2f(u,0);glVertex2f(ends[i],0);glTexCoord2f(u,1);glVertex2f(ends[i],244);
 }
 glEnd();glDisable(GL_TEXTURE_2D);glDisable(GL_BLEND);
 float max_knots=jet?900.f:300.f;
 dial_hand(304,-135.f+270.f*fminf(max_knots,s->cockpit_speed*1.9438445f)/max_knots,56,3);
 if(jet){
  dial_hand(159,flight[3]*57.29578f,37,2.4f);
  dial_hand(841,-130.f+260.f*flight[4],36,2.4f);
 }
 float feet=s->cockpit_altitude*3.28084f;
 dial_hand(696,feet*.0036f,22,5);dial_hand(696,feet*.036f,36,3.8f);dial_hand(696,feet*.36f,56,2.3f);
 glPushMatrix();glTranslatef(500,146,0);glRotatef(-55.f*flight[1],0,0,1);
 float pitch=-flight[2]*35.f;
 for(int ground=0;ground<=1;ground++){
  glBegin(GL_QUAD_STRIP);
  for(int i=0;i<=64;i++){
   float a=3.141593f*i/64,x=-54.f*cosf(a),cap=54.f*sinf(a),line=fminf(cap,fmaxf(-cap,pitch));
   if(ground)glColor3f(.64f,.41f,.23f);else glColor3f(.22f,.45f,.61f);
   glVertex2f(x,ground?line:-cap);
   if(ground)glColor3f(.40f,.27f,.18f);else glColor3f(.49f,.68f,.75f);
   glVertex2f(x,ground?cap:line);
  }
  glEnd();
 }
 glColor3f(.93f,.90f,.80f);glBegin(GL_LINES);
 for(int j=-2;j<=2;j++){
  float y=pitch+j*9.f;if(fabsf(y)>=54.f)continue;
  float span=j==0?sqrtf(54*54-y*y):j%2?9.f:15.f;
  glVertex2f(-span,y);glVertex2f(span,y);
 }
 glEnd();glPopMatrix();
 glColor3f(.98f,.73f,.22f);glRectf(466,144,490,148);glRectf(510,144,534,148);
 glRectf(497,144,503,149);
}
/* Swept canopy bow and combiner glass of the civilian research cockpit. */
static void research_cockpit(struct gpu_scene *s,const float *flight,int w,int h){
 glMatrixMode(GL_PROJECTION);glLoadIdentity();glOrtho(-1,1,-1,1,-1,1);
 glMatrixMode(GL_MODELVIEW);glLoadIdentity();
 glTranslatef(-1.24f*tanf(s->cockpit_look_yaw),-1.24f*w/h*tanf(s->cockpit_look_pitch),0);
 glDisable(GL_TEXTURE_2D);glDisable(GL_DEPTH_TEST);glUseProgram(0);
 glBegin(GL_QUAD_STRIP);
 for(int i=0;i<=80;i++){
  float a=i*.039269908f,x=cosf(a),y=sinf(a);
  glColor3f(.08f,.12f,.14f);glVertex2f(1.12f*x,.78f-1.76f*y);
  glColor3f(.28f,.34f,.36f);glVertex2f(1.15f*x,.78f-1.80f*y);
 }
 glEnd();
 glBegin(GL_TRIANGLE_FAN);glColor3f(.055f,.08f,.09f);
 glVertex2f(0,1.1f);glVertex2f(-1.1f,1);glVertex2f(-.49f,.78f);
 glVertex2f(-.26f,.68f);glVertex2f(.26f,.68f);glVertex2f(.49f,.78f);glVertex2f(1.1f,1);
 glEnd();
 glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
 glColor4f(.27f,.73f,.67f,.17f);glBegin(GL_QUADS);
 glVertex2f(-.26f,.67f);glVertex2f(-.20f,.26f);glVertex2f(.20f,.26f);glVertex2f(.26f,.67f);glEnd();
 glDisable(GL_BLEND);
 glTranslatef(0,.47f,0);glScalef((float)h/w,1,1);
 glColor3f(.55f,1.f,.72f);glRectf(-.035f,-.003f,.035f,.003f);
 glRotatef(-55.f*flight[1],0,0,1);
 glTranslatef(0,-.12f*flight[2],0);
 glRectf(-.10f,-.003f,-.05f,.003f);glRectf(.05f,-.003f,.10f,.003f);
}
/* Low driver-eye silhouettes leave the street and intersections visible. */
/* Screen-fixed glass, with blade lengths in isotropic screen units. */
static void wet_windshield(int w,int h,int weather,float age){
 if(weather!=2 && weather!=5 && weather!=6)return;
 float aspect=(float)h/w,length=fminf(1.38f,.91f/aspect);
 float period=weather==5?1.05f:weather==2?2.7f:3.8f;
 float swing=weather==5?1.f:1.4f;
 float phase=fmodf(age,period);
 float sweep=.10f+1.73f*(.5f-.5f*cosf(6.283185f*fminf(phase/swing,1.f)));
 glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
 glBegin(GL_QUADS);
 int count=weather==5?240:weather==2?115:80;
 for(int i=0;i<count;i++){
  float life=1.6f+.13f*(i%13),clock=age/life+i*.38197f;
  unsigned seed=(i+1u)*2654435761u+(unsigned)floorf(clock)*2246822519u;
  seed^=seed>>16;seed*=0x85ebca6bu;seed^=seed>>13;
  float x=(seed&65535)/32768.f-1.f,y=(seed>>16)/32768.f-1.f;
  float elapsed=(clock-floorf(clock))*life;
  int wiped=0;
  for(int side=0;side<2;side++){
   float dx=(x-(-.91f+.94f*side))/aspect,dy=y+.86f;
   float angle=atan2f(dy,dx),r=hypotf(dx,dy)/length;
   if(r<.21f || r>1.f || angle<.10f || angle>1.83f)continue;
   float pass=acosf(fmaxf(-1.f,fminf(1.f,1.f-2.f*(angle-.10f)/1.73f)))*swing/6.283185f;
   float since=fminf(fmodf(phase-pass+period,period),fmodf(phase-(swing-pass)+period,period));
   if(since<elapsed){wiped=1;break;}
  }
  if(wiped)continue;
  float radius=.0025f+.0009f*(i%4);
  glColor4f(.78f,.86f,.92f,.44f);glVertex2f(x-radius*aspect,y);glVertex2f(x,y+radius);
  glColor4f(.18f,.28f,.36f,.40f);glVertex2f(x+radius*aspect,y);glVertex2f(x,y-radius*1.6f);
 }
 glEnd();glDisable(GL_BLEND);
 for(int side=0;side<2;side++){
  glPushMatrix();glTranslatef(-.91f+.94f*side,-.86f,0);glScalef(aspect*length,length,1);
  glRotatef(sweep*57.29578f,0,0,1);
  glColor3f(.13f,.15f,.16f);glRectf(0,-.006f,.64f,.006f);
  glColor3f(.045f,.055f,.06f);glRectf(.21f,-.010f,1.f,.010f);glPopMatrix();
 }
}
#include "car_interior.h"

static void street_cockpit(const float *ride,int w,int h,int weather,float age){
 glMatrixMode(GL_PROJECTION);glLoadIdentity();glOrtho(-1,1,1,-1,-1,1);
 glMatrixMode(GL_MODELVIEW);glLoadIdentity();glDisable(GL_TEXTURE_2D);
 glDisable(GL_DEPTH_TEST);glUseProgram(0);
 if(ride[0]==12.f){
  wet_windshield(w,h,weather,age);
  glBegin(GL_QUAD_STRIP);
  for(int i=0;i<=48;i++){
   float x=(i-24)/24.f,rise=x*x;
   glColor3f(.29f,.39f,.44f);glVertex2f(x,-.79f-.05f*rise);
   glColor3f(.07f,.13f,.16f);glVertex2f(x,-.88f-.05f*rise);
  }
  glEnd();glColor3f(.09f,.10f,.11f);glRectf(-1,-1,1,-.91f);
  glTranslatef(-.14f,-1.12f,0);glScalef((float)h/w,1,1);
  glRotatef(-55.f*ride[1],0,0,1);
  glBegin(GL_QUAD_STRIP);
  for(int i=0;i<=64;i++){
   float a=i*.09817477f,x=cosf(a),y=sinf(a);
   glColor3f(.12f,.13f,.14f);glVertex2f(.28f*x,.28f*y);
   glColor3f(.24f,.25f,.26f);glVertex2f(.31f*x,.31f*y);
  }
  glEnd();glColor3f(.12f,.13f,.14f);glRectf(-.29f,-.018f,.29f,.018f);
 }else if(ride[0]==16.f){
  glTranslatef(0,-.82f,0);glRotatef(-8.f*ride[1],0,0,1);
  glColor3f(.14f,.16f,.16f);glRectf(-.35f,-.025f,.35f,.018f);
  glColor3f(.28f,.63f,.46f);glRectf(-.018f,-.23f,.018f,0);
 }else{
  glTranslatef(0,-.91f,0);glRotatef(-5.f*ride[1],0,0,1);
  for(int side=-1;side<=1;side+=2){
   glBegin(GL_QUAD_STRIP);
   for(int i=0;i<=16;i++){
    float t=i/16.f,y=.14f*sinf(t*1.85f);
    if(i>11)glColor3f(.07f,.08f,.08f);else glColor3f(.64f,.67f,.66f);
    glVertex2f(side*t*.75f,y);
    glColor3f(.16f,.18f,.18f);glVertex2f(side*t*.75f,y-(i>11?.047f:.028f));
   }
   glEnd();
  }
  glColor3f(.13f,.15f,.16f);
  if(ride[0]==13.f)glRectf(-.15f,-.09f,.15f,.10f);
  else glRectf(-.035f,-.10f,.035f,.025f);
 }
}
static void flight_equipment(struct gpu_scene *s,const float *flight,int w,int h,int weather,float age,float daylight){
 if(flight[0]==15.f)return;
 if(flight[0]==20.f || flight[0]==21.f){car_interior(s,flight,w,h,weather,age,daylight);return;}
 if((flight[0]>=12.f && flight[0]<=14.f) || flight[0]==16.f){street_cockpit(flight,w,h,weather,age);return;}
 if(flight[0]==9.f){research_cockpit(s,flight,w,h);instrument_panel(s,flight,w,h);return;}
 int powered=flight[0]>.5f;
 float aspect=(float)w/h;
 glMatrixMode(GL_PROJECTION);glLoadIdentity();
 glFrustum(-.91,.91,.91/aspect,-.91/aspect,1.,12.);
 glMatrixMode(GL_MODELVIEW);glLoadIdentity();
 /* Keep the overhead equipment in view with a tall phone viewport. */
 glScalef(1,1/aspect,1);
 if(flight[0]!=2.f)glRotatef(-7.f*flight[1],0,0,1);
 if(flight[0]!=18.f && flight[0]!=19.f)glTranslatef(0,.17f*flight[2],0);
 glDisable(GL_DEPTH_TEST);glUseProgram(0);
 if(flight[0]==18.f || flight[0]==19.f){
  int kayak=flight[0]==19.f;
  glDisable(GL_TEXTURE_2D);
  for(int side=-1;side<=1;side+=2){
   glColor3f(kayak?.83f:.49f,kayak?.27f:.31f,.12f);
   glBegin(GL_QUAD_STRIP);
   for(int i=0;i<=12;i++){
    float t=i/12.f,width=(kayak?.42f:.57f)*(1.f-t*t);
    float z=-1.05f-2.f*t,y=-.73f+.24f*t*t;
    glVertex3f(side*width,y,z);
    glVertex3f(side*width*(kayak?.25f:.92f),y+(kayak?.05f:-.09f),z);
   }
   glEnd();
  }
  glPushMatrix();glTranslatef(.33f,-.64f,-1.35f);
  glRotatef((kayak?52.f:20.f)*sinf(flight[2]),0,0,1);
  glColor3f(.55f,.39f,.21f);glRectf(-.54f,-.014f,.58f,.014f);
  glColor3f(.84f,.62f,.26f);glRectf(.50f,-.065f,.80f,.065f);
  if(kayak)glRectf(-.81f,-.065f,-.50f,.065f);
  glPopMatrix();return;
 }
 if(flight[0]==17.f){
  /* Two curved windshield posts leave the pilot a view down to the skids. */
  glDisable(GL_TEXTURE_2D);glColor3f(.14f,.17f,.18f);
  for(int side=-1;side<=1;side+=2){
   glBegin(GL_QUAD_STRIP);
   for(int i=0;i<=12;i++){
    float u=i/12.f,x=side*(1.03f+.24f*sinf(u*3.14159f));
    glVertex3f(x,1.4f-2.8f*u,-1.6f);glVertex3f(x+side*.065f,1.4f-2.8f*u,-1.6f);
   }
   glEnd();
  }
  return;
 }
 if(flight[0]==10.f || flight[0]==11.f){
  glDisable(GL_TEXTURE_2D);
  int balloon=flight[0]==11.f;
  for(int side=-1;side<=1;side+=2){
   float x=(float)side;
   glColor3f(.23f,.20f,.15f);glBegin(GL_QUADS);
   glVertex3f(.93f*x,-1.5f,-1.6f);glVertex3f(.97f*x,-1.5f,-1.6f);
   glVertex3f(1.22f*x,1.5f,-1.6f);glVertex3f(1.20f*x,1.5f,-1.6f);glEnd();
  }
  if(balloon){
   glColor3f(.42f,.27f,.14f);glBegin(GL_QUADS);
   glVertex3f(-1.6f,-1.f,-1.5f);glVertex3f(1.6f,-1.f,-1.5f);
   glVertex3f(1.6f,-1.5f,-1.5f);glVertex3f(-1.6f,-1.5f,-1.5f);glEnd();
  }else{
   for(int i=-8;i<8;i++){
    float x=i*.19f,xx=x+.19f;
    glColor3f(i%2?.83f:.94f,i%2?.42f:.69f,.18f);glBegin(GL_QUADS);
    glVertex3f(x,.95f-.14f*x*x,-1.4f);glVertex3f(xx,.95f-.14f*xx*xx,-1.4f);
    glVertex3f(xx,1.3f,-1.4f);glVertex3f(x,1.3f,-1.4f);glEnd();
   }
  }
  return;
 }
 if(flight[0]>=5.f){
  glTranslatef(.87f,-1.05f,-1.88f);glScalef(1,-1,1);
  if(flight[0]==5.f||flight[0]==6.f){
   unsigned slot=flight[0]==6.f;
   glScalef(3.8f,-3.8f,3.8f);glRotatef(162,0,1,0);
   glRotatef(slot?-22.f:-8.f,1,0,0);
   glPushAttrib(GL_DEPTH_BUFFER_BIT|GL_VIEWPORT_BIT|GL_TEXTURE_BIT);
   glEnable(GL_DEPTH_TEST);glDepthMask(GL_TRUE);glDepthFunc(GL_LEQUAL);glDepthRange(0.,.001);
   glActiveTexture(GL_TEXTURE0);glDisable(GL_TEXTURE_2D);
   glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);
   glBindBuffer(GL_ARRAY_BUFFER,s->snack_mesh[slot]);
   glEnableClientState(GL_VERTEX_ARRAY);glEnableClientState(GL_COLOR_ARRAY);
   glVertexPointer(3,GL_FLOAT,6*sizeof(float),0);glColorPointer(3,GL_FLOAT,6*sizeof(float),(const void *)(3*sizeof(float)));
   glDrawArrays(GL_TRIANGLES,0,s->snack_count[slot]);
   glPopClientAttrib();glPopAttrib();
  }else if(flight[0]==7.f){
   glScalef(2.f,-2.f,2.f);glTranslatef(.19f,-.91f,-.14f);
   market_flowers();
  }else if(flight[0]==8.f){
   for(int band=0;band<3;band++){
    float y=band==0?-.22f:band==1?-.15f:.08f;
    float end=band==0?-.15f:band==1?.08f:.24f,r=band==0?.157f:.15f;
    glBegin(GL_QUAD_STRIP);
    for(int i=0;i<=32;i++){
     float a=i*.19634954f,light=.8f+.18f*cosf(a);
     glColor3f((band==0?.74f:band==1?.83f:.97f)*light,
               (band==0?.64f:band==1?.43f:.83f)*light,(band==1?.12f:.44f)*light);
     glVertex3f(r*cosf(a),y,r*sinf(a));glVertex3f(r*cosf(a),end,r*sinf(a));
    }
    glEnd();
   }
   market_body(0,-.22f,0,.157f,.022f,.157f,.72f,.62f,.38f);

  }
  return;
 }
 if(flight[0]>=2.f){
  if(flight[0]==2.f){
   instrument_panel(s,flight,w,h);
  }else if(flight[0]==3.f){
   glBegin(GL_TRIANGLES);glColor3f(.67f,.74f,.72f);glVertex3f(-1.7f,-1.8f,-1.5f);
   glVertex3f(0,-.9f,-3.3f);glColor3f(.38f,.49f,.50f);glVertex3f(1.7f,-1.8f,-1.5f);glEnd();
  }else{
   /* Painted deck, bulwark, uprights and stainless top rail. */
   glBegin(GL_QUADS);
   glColor3f(.22f,.31f,.29f);glVertex3f(-3,-1.7f,-1.1f);glVertex3f(3,-1.7f,-1.1f);
   glVertex3f(3,-1.7f,-2.8f);glVertex3f(-3,-1.7f,-2.8f);
   glColor3f(.75f,.78f,.73f);glVertex3f(-3,-1.7f,-2.8f);glVertex3f(3,-1.7f,-2.8f);
   glVertex3f(3,-1.29f,-2.8f);glVertex3f(-3,-1.29f,-2.8f);
   for(int i=-2;i<=2;i++){
    float u=.58f+1.18f*i;
    glColor3f(.68f,.72f,.70f);glVertex3f(u,-1.35f,-2.8f);glVertex3f(u+.036f,-1.35f,-2.8f);
    glVertex3f(u+.036f,-.73f,-2.8f);glVertex3f(u,-.73f,-2.8f);
   }
   for(int i=0;i<2;i++){
    float v=-.75f-i*.30f;
    glColor3f(.56f,.62f,.61f);glVertex3f(-3,v,-2.8f);glVertex3f(3,v,-2.8f);
    glColor3f(.87f,.90f,.86f);glVertex3f(3,v+.034f,-2.8f);glVertex3f(-3,v+.034f,-2.8f);
   }
   glEnd();
  }
  return;
 }
 for(int side=-1;side<=1;side+=2){
  if(powered){
   glColor3f(.32f,.33f,.29f);glBegin(GL_LINES);
   for(int line=0;line<5;line++){
    float u=.30f+.15f*line;
    glVertex3f(side*1.38f,-.08f,-1.72f);
    glVertex3f(side*3.65f*u,2.60f-.99f*u*u,-3.7f+.55f*u*u);
   }
   glEnd();
   glColor3f(.15f,.19f,.18f);glBegin(GL_QUADS);
   glVertex3f(side*1.35f,-.08f,-1.72f);glVertex3f(side*1.41f,-.08f,-1.72f);
   glVertex3f(side*1.63f,-.75f,-1.72f);glVertex3f(side*1.54f,-.75f,-1.72f);glEnd();
  }else{
   glBegin(GL_QUAD_STRIP);
   for(int i=0;i<=8;i++){
    float a=i*.785398f,c=cosf(a),sn=sinf(a),shine=.65f+.25f*c;
    glColor3f(shine*.88f,shine*.95f,shine);
    glVertex3f(side*.28f+.032f*c,2.75f,-3.8f+.032f*sn);
    glVertex3f(side*1.58f+.032f*c,-1.20f,-1.55f+.032f*sn);
   }
   glEnd();
  }
 }
 const int ribs=powered?32:14;
 for(int rib=0;rib<ribs;rib++){
  for(int strip=0;strip<4;strip++){
   glBegin(GL_TRIANGLE_STRIP);
   for(int i=0;i<=10;i++){
    float chord=i*.1f;
    for(int k=0;k<2;k++){
     float t=(strip+k)*.25f,puff=sinf(t*3.14159f);
     float u=2.f*(rib+t)/ribs-1.f;
     float light=.77f+(powered?.18f:.045f)*puff+.09f*sinf(chord*3.14159f)-.07f*u;
     if(powered && i==0)light*=.50f;
     flight_sail_vertex(powered,u,chord,puff,light);
    }
   }
   glEnd();
  }
 }
}

/* A feathered ribbon through the beam axis faces the viewer. Scale
 * its width by the projected ellipse of the headlight, and let the
 * existing depth buffer occlude it behind vehicles and buildings. */
static void headlight_scatter(const struct gpu_scene *s,int weather,float daylight,float east,float eye,float north){
 const float density[]={0,.34f,.29f,0,1,.59f,.46f,0};
 float mist=fmaxf(density[weather],s->marine_fog*.65f);
 if(mist<=0 || !s->headlamp_count)return;
 glPushAttrib(GL_ENABLE_BIT|GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT|GL_LIGHTING_BIT|GL_CURRENT_BIT);
 glUseProgram(0);glDisable(GL_LIGHTING);glDisable(GL_TEXTURE_2D);
 glEnable(GL_DEPTH_TEST);glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE);
 glDepthMask(GL_FALSE);glShadeModel(GL_SMOOTH);
 for(int i=0;i<s->headlamp_count;i++){
  const float *source=s->headlamps[i],*aim=source+4;
  float dx=source[0]-east,dz=source[2]-north;
  float strength=mist*(1.f-.65f*daylight)*fminf(1.f,(120.f-hypotf(dx,dz))/50.f);
  if(strength<=0)continue;
  for(int side=-1;side<=1;side+=2){
   if(side>0 && source[3]==0)break;
   float lateral=dx*aim[1]-dz*aim[0]+side*source[3];
   float slope=aim[2]-.012f;
   float height=source[1]-eye-slope*(dx*aim[0]+dz*aim[1]);
   float norm=fmaxf(.001f,hypotf(lateral,height));
   float v=-lateral/norm;
   /* Avoid slicing through the pavement when viewed from the driver's seat. */
   v*=fminf(1.f,fmaxf(0.f,(norm-1.f)*.5f));
   float u=copysignf(sqrtf(fmaxf(0.f,1.f-v*v)),height);
   float spread=hypotf(u*aim[3],v*.064f);
   glPushMatrix();glTranslatef(dx,source[1]-eye,dz);
   glRotatef(atan2f(aim[0],aim[1])*57.29578f,0,1,0);
   glTranslatef(side*source[3],0,0);
   const float reach[]={.1f,1.8f,5.f,12.f,23.f,45.f};
   const float gain[]={0.f,.13f,.145f,.09f,.04f,0.f};
   for(int band=0;band<5;band++){
    glBegin(GL_QUAD_STRIP);
    for(int k=-8;k<=8;k++){
     float t=k*.125f,falloff=(1.f-t*t)*(1.f-t*t);
     for(int j=band;j<=band+1;j++){
      float d=reach[j],r=t*(.23f+spread*d);
      glColor4f(1.f,.94f,.80f,strength*gain[j]*falloff);
      glVertex3f(u*r,v*r+slope*d,d);
     }
    }
    glEnd();
   }
   glPopMatrix();
  }
 }
 glPopAttrib();
}

/* Reading the probe arms the following draw. This function does no GL
 * work, since SDL may already have switched contexts for presentation. */
const char *pocket_scene_rainier_gpu(void *ptr,Uint64 *out,unsigned count){
 struct gpu_scene *s=ptr;
 if(!s || !out || count<8+RIVER_QUERIES)return NULL;
 struct river_timer *t=&s->timer;
 t->requested=1;
 t->profiling=count>=9+2*RIVER_QUERIES;
 if(!t->checked)return NULL;
 out[0]=t->width;out[1]=t->height;out[2]=t->result!=NULL;
 out[3]=t->pending;out[4]=t->skipped;out[5]=t->ready;
 out[6]=t->grid_rows;out[7]=t->grid_triangles;
 memcpy(out+8,t->ns,t->ready*sizeof(*out));
 if(count>8+RIVER_QUERIES)out[8+RIVER_QUERIES]=t->direct_frames;
 if(t->profiling)for(unsigned i=0;i<t->ready;i++)out[9+RIVER_QUERIES+i]=t->completed[i];
 t->ready=0;
 return (const char *)t->renderer;
}

/* Submission times, including any driver waits. Never fence the GPU for
 * verification. The mirror pass, when refreshed, precedes the main view. */
int pocket_scene_rainier_times(void *ptr,double *ms,unsigned count){
 const struct gpu_scene *s=ptr;
 if(!s || !ms || count+1!=sizeof(s->rainier_marks)/sizeof(Uint64))return -1;
 double scale=1000./SDL_GetPerformanceFrequency();
 for(unsigned i=0;i<count;i++)ms[i]=(s->rainier_marks[i+1]-s->rainier_marks[i])*scale;
 return 0;
}

int pocket_scene_rainier(void *ptr,int x,int y,int w,int h,const float *vertices,unsigned count,
                         unsigned terrain_count,const unsigned *indices,unsigned ni,
                         const struct rainier_animal *animals,unsigned na,
                         float east,float eye,float north,float yaw,float pitch,float age,int picked,float direction,int fed,int high,const unsigned char *shadows,const float *hikers,unsigned nh,const float *marker,const float *ripple,int lens,unsigned char *photo,int photo_animal,float focal,int camp,int season,int weather,float originY,float daylight,float sun_angle,float center_x,float center_z,const float *grove,unsigned grove_count,unsigned water_count,unsigned omit_first,unsigned omit_end,const float *aircraft,const float *market,unsigned market_count,const float *anchors,unsigned ranges){
 struct gpu_scene *s=ptr;
 if(s)s->rainier_marks[0]=SDL_GetPerformanceCounter();
 int advanced=s && (high&32) && !photo && lens<0 && focal<=1.f && !s->bloom_shader_failed;
 int tunnel=(high&64)!=0,mirror_alerts=(high>>7)&3;
 int resolution_step=(high>>3)&3;
 int winter_snow_cover=(high & 4)!=0,rich_light=(high & 2)!=0;high &= 1;
 /* The VBO is sized to this scene. Survey range endpoints are binary32
  * vertex offsets, exact through 2^24. Keep the separate wildlife allowance
  * and check actual GPU allocation below. See river_scene_cache.py. */
 const unsigned terrain_limit=1u<<24;
 if(!s||w<1||h<1||count<3||terrain_count>terrain_limit||count>terrain_limit+65536u||(!vertices&&!s->rainier_buffer))
  return SDL_SetError("Invalid Rainier scene (%dx%d, %u vertices, %u terrain, uploaded %d, cached %u)",w,h,count,terrain_count,vertices!=NULL,s?s->rainier_buffer:0);
 if(market_count>96||(market_count&&!market))return SDL_SetError("Invalid Rainier actor buffer (%u actors)",market_count);
 if(omit_first>omit_end||omit_end>terrain_count||(omit_end&&water_count)||water_count>terrain_count||terrain_count>count)
  return SDL_SetError("Invalid Rainier terrain ranges (omit %u..%u, water %u, terrain %u of %u)",omit_first,omit_end,water_count,terrain_count,count);
 /* The neighborhood VBO grows to fit the mesh, including bridges and street furniture. */
 if(grove_count>INT_MAX/(7*sizeof(float)))return SDL_SetError("Rainier neighborhood too large (%u vertices)",grove_count);
 if(nh>7||(nh&&!hikers)||na>64||(!animals&&na))return SDL_SetError("Invalid Rainier wildlife or hiker count (%u animals, %u hikers)",na,nh);
 if(ni>2000000||(!!vertices!=!!indices)||(!indices&&!s->rainier_indices))
  return SDL_SetError("Invalid Rainier index buffer (%u indices, supplied %d, cached %u)",ni,indices!=NULL,s->rainier_indices);
 if(ranges && (!anchors||!vertices||ranges>terrain_count/3))return SDL_SetError("Invalid survey anchors");
 for(unsigned i=0;i<ranges;i++){
  const float *a=anchors+i*4;
  if(!(a[0]>=0 && a[0]<a[1] && a[1]<=terrain_count && (!i||a[0]>=a[-3])) ||
     !isfinite(a[2]) || !isfinite(a[3]))return SDL_SetError("Invalid survey anchor range");
 }
 unsigned indexable_land=lens==-2 && !water_count?terrain_count:0;
 for(unsigned i=0;i<na;i++){
  const struct rainier_animal *a=animals+i;
  if(a->first<terrain_count || a->second<terrain_count){
   if(!vertices && s->land_saved)return SDL_SetError("Wildlife pose overlaps indexed terrain");
   indexable_land=0;
  }
  if(!a->stride||a->stride>count||a->first>count-a->stride||a->second>count-a->stride||
     a->index>ni||a->count>ni-a->index)return SDL_SetError("Invalid Rainier wildlife span");
  if(indices)for(unsigned j=0;j<a->count;j++)if(indices[a->index+j]>=a->stride)return SDL_SetError("Invalid Rainier wildlife index");
 }
 if(scene_target(s,s->canvas)||SDL_RenderFlush(s->device))return -1;
 if(!s->rainier_program){s->rainier_program=rainier_program();if(!s->rainier_program)return -1;}
 if(!s->atmosphere){s->atmosphere=atmosphere_program();if(!s->atmosphere)return -1;}
 if(lens==-2 && !s->distant_ground){s->distant_ground=distant_ground_program();if(!s->distant_ground)return -1;}
 if(lens==-2 && daylight<.66f && !s->city_lights){
  s->city_lights=city_light_program();
  if(!s->city_lights)return -1;
 }
 river_timer_begin(&s->timer);
 GLint previous_program,previous_buffer,previous_indices,previous_depth;
 glGetIntegerv(GL_CURRENT_PROGRAM,&previous_program);
 glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&previous_buffer);
 glGetIntegerv(GL_ELEMENT_ARRAY_BUFFER_BINDING,&previous_indices);
 glGetIntegerv(GL_RENDERBUFFER_BINDING,&previous_depth);
 glPushAttrib(GL_ALL_ATTRIB_BITS);glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);
 if(!s->rainier_buffer)glGenBuffers(1,&s->rainier_buffer);
 glBindBuffer(GL_ARRAY_BUFFER,s->rainier_buffer);
 if(vertices){river_upload_vertices(s,vertices,count,indexable_land,terrain_count,anchors,ranges);river_bounds_build(&s->river_blocks,vertices,terrain_count,RIVER_BATCH);
  mark_regional_ground(s,vertices,lens==-2?terrain_count:0);}
 if(!s->rainier_indices)glGenBuffers(1,&s->rainier_indices);
 glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,s->rainier_indices);
 if(indices)glBufferData(GL_ELEMENT_ARRAY_BUFFER,(size_t)ni*sizeof(*indices),indices,GL_STATIC_DRAW);
 if(!s->rainier_depth)glGenRenderbuffers(1,&s->rainier_depth);
 glBindRenderbuffer(GL_RENDERBUFFER,s->rainier_depth);
 if(s->rainier_w!=s->width||s->rainier_h!=s->height){
  glRenderbufferStorage(GL_RENDERBUFFER,GL_DEPTH_COMPONENT24,s->width,s->height);
  s->rainier_w=s->width;s->rainier_h=s->height;
 }
 glFramebufferRenderbuffer(GL_FRAMEBUFFER,GL_DEPTH_ATTACHMENT,GL_RENDERBUFFER,s->rainier_depth);
 int result=0;
 if(vertices){
  GLint vb=0,ib=0;glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&vb);
  glGetBufferParameteriv(GL_ELEMENT_ARRAY_BUFFER,GL_BUFFER_SIZE,&ib);
  if(vb!=(GLint)((count-s->land_saved)*7*sizeof(float))||ib!=(GLint)(ni*sizeof(unsigned))){
   SDL_SetError("Insufficient graphics memory for Rainier geometry");result=-2;goto done;
  }
 }
 if(grove && grove_count){
  if(!s->rainier_grove)glGenBuffers(1,&s->rainier_grove);
  glBindBuffer(GL_ARRAY_BUFFER,s->rainier_grove);
  GLsizeiptr bytes=(GLsizeiptr)grove_count*7*sizeof(float);
  glBufferData(GL_ARRAY_BUFFER,bytes,grove,GL_DYNAMIC_DRAW);
  GLint allocated=0;glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&allocated);
  glBindBuffer(GL_ARRAY_BUFFER,s->rainier_buffer);
  if(allocated!=bytes){
   s->rainier_grove_count=0;
   result=SDL_SetError("Could not allocate Rainier neighborhood buffer (%u vertices)",grove_count);goto done;
  }
  s->rainier_grove_count=grove_count;
  river_bounds_build(&s->grove_blocks,grove,s->rainier_grove_count,CITY_BATCH);
 }
 if(glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE){
  glRenderbufferStorage(GL_RENDERBUFFER,GL_DEPTH_COMPONENT16,s->width,s->height);
  if(glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE){
   result=SDL_SetError("Rainier depth buffer unavailable");goto done;
  }
 }
 /* Draw one short rear frustum into the corner of the existing target before
  * the main clear. The two views share all geometry, poses and uploads. */
 int front=aircraft && aircraft[0]==20.f && !photo;
 if(!front || advanced!=s->mirror_split){
  memset(s->mirror_w,0,sizeof(s->mirror_w));
  s->mirror_next=0;
 }
 s->mirror_split=advanced;
 s->mirror_alerts=mirror_alerts;
 Uint32 now=SDL_GetTicks(),elapsed=now-s->mirror_time;
 /* A long upload must not consume the entire dissolve between presents.
  * Advance once for the main view and all mirrors, even across tick wrap. */
 Uint32 city_step=now-s->city_tick;
 s->city_tick=now;
 s->city_clock+=city_step<CITY_FADE_MS/6?city_step:CITY_FADE_MS/6;
 float view[16]={0},camera[]={east,eye,north},jitter[2]={0};
 if(advanced){
  advanced=river_color_target(s,w,h) && history_targets(s,w,h);
  if(advanced){
   float phase=(s->history_phase^=1)?.25f:-.25f;
   jitter[0]=phase/w;jitter[1]=-phase/h;
  }
 }
 if(!advanced && (s->scene_history || s->scene_z)){
  river_drop_targets(s);
  glDeleteTextures(1,&s->scene_history);glDeleteTextures(1,&s->scene_z);
  s->scene_history=s->scene_z=0;
  s->history_valid=s->history_w=s->history_h=0;
 }
 float glare=fmaxf(0.f,-sinf(yaw)*cosf(sun_angle)-cosf(yaw)*sinf(sun_angle));
 float target=tunnel?1.34f:1.f-.13f*daylight*powf(glare,12.f)*(weather==0);
 if(!s->last_exposure || now-s->last_exposure>1500)s->exposure=target;
 else s->exposure+=(target-s->exposure)*(1.f-expf(-(float)(now-s->last_exposure)/(tunnel?580.f:220.f)));
 s->last_exposure=now;
 int refresh=front && (!s->mirror_w[0] || (elapsed>=(advanced?24u:rich_light?50u:110u) &&
             (rich_light || ++s->mirror_frames>=3 || elapsed>=450u)));
 const int main_w=w,main_h=h,main_high=high,main_light=rich_light,main_weather=weather;
 const float main_yaw=yaw,main_pitch=pitch;
 s->rainier_marks[1]=SDL_GetPerformanceCounter();
 for(int mirror=refresh;mirror>=0;mirror--){
 if(!mirror)s->rainier_marks[2]=SDL_GetPerformanceCounter();
 /* High rotates one rear pass between the windscreen and two doors.
  * Move the eye to the glass before culling, including on a head turn. */
 int slot=mirror && advanced?s->mirror_next:0;
 /* Resolve the door the driver turns toward on the next refresh. */
 if(mirror && advanced && s->mirror_w[0] && fabsf(aircraft[5])>.28f){
  int facing=aircraft[5]<0?1:2;
  if(!s->mirror_w[facing] || slot!=0)slot=facing;
 }
 int side=slot==1?-1:slot==2?1:0;
 w=mirror?(int)fminf(main_w,side?192:main_light?448:256):main_w;
 h=mirror?(int)fmaxf(1,fminf(main_h,w/(side?2:4))):main_h;
 float forward=mirror?main_yaw-aircraft[5]:main_yaw;
 float offset=side*(aircraft && aircraft[3]==12.f?1.32f:1.02f);
 east=camera[0]+offset*cosf(forward);north=camera[2]-offset*sinf(forward);
 eye=camera[1]-(side?.16f:0.f);
 yaw=forward+(mirror?3.14159265f-.43f*side:0.f);pitch=mirror?.055f:main_pitch;
 high=mirror?0:main_high;rich_light=mirror?0:main_light;weather=main_weather;
 glUseProgram(0);glDisable(GL_TEXTURE_2D);glDisable(GL_LIGHTING);glDisable(GL_BLEND);
 glDisable(GL_CULL_FACE);glEnable(GL_DEPTH_TEST);glDepthMask(GL_TRUE);glDepthFunc(GL_LEQUAL);
 int rw=w,rh=h;
 if(!mirror && resolution_step && !photo && w>=480 && h>=300){
  int scale=resolution_step==1?85:resolution_step==2?70:56;
  int width=(w*scale+50)/100,height=(h*scale+50)/100;
  if(river_color_target(s,width,height)){rw=width;rh=height;}
 }
 if(!mirror){s->timer.width=rw;s->timer.height=rh;}
 /* Reserve a depth value for the sky even on a 16-bit depth buffer. */
 glDepthRange(0.,.99998);
 GLint canvas=0;
 int direct_target=!mirror && advanced && rich_light && rw==w && rh==h && s->scene_fbo[0];
 if(direct_target){
  if(s->timer.requested)s->timer.direct_frames++;
  glGetIntegerv(GL_FRAMEBUFFER_BINDING,&canvas);
  glBindFramebuffer(GL_FRAMEBUFFER,s->scene_fbo[0]);
 }
 int vx=direct_target?0:x,vy=direct_target?0:y;
 glViewport(vx,vy,rw,rh);glEnable(GL_SCISSOR_TEST);glScissor(vx,vy,w,h);
 const GLfloat sky[]={.54f,.69f,.79f,1.f};
 glClearColor(sky[0],sky[1],sky[2],1);glClearDepth(1.);glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
 /* The opaque hood and dashboard cover the bottom of the forward view.
  * Leave a filter margin above the cut for resampling. The rear texture,
  * photographs and angled views still use their entire target. */
 int crop=front && fabsf(aircraft[5])<.001f && !mirror && rh>=200;
 int drawn_rows=crop?(int)ceilf(rh*car_visible_height(aircraft,1.f))+(rich_light?10:3):rh;
 if(crop)glScissor(vx,vy,rw,drawn_rows);
 glDisable(GL_FOG);
 glUseProgram(s->rainier_program);
 if(!s->empty_map){
  /* Sampler units belong to the linked program and survive camera changes. */
  static const char *const samplers[]={"flightPhoto","marketMaterials","soundWater","groundDetail",
                                       "quadGround","mediumDelta","fineDelta","circuit","pools","foliage"};
  for(unsigned i=0;i<sizeof(samplers)/sizeof(*samplers);i++)
   glUniform1i(glGetUniformLocation(s->rainier_program,samplers[i]),i+1);
  glGenTextures(1,&s->empty_map);glBindTexture(GL_TEXTURE_2D,s->empty_map);
  const unsigned char black[]={0,0,0,255};
  glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
  glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);glPixelStorei(GL_UNPACK_SKIP_ROWS,0);
  glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,1,1,0,GL_RGBA,GL_UNSIGNED_BYTE,black);
  glPopClientAttrib();
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
 }
 /* All other units get an explicit binding before the first draw. */
 if(lens!=-2){
  glActiveTexture(GL_TEXTURE1);glBindTexture(GL_TEXTURE_2D,s->empty_map);
  glActiveTexture(GL_TEXTURE6);glBindTexture(GL_TEXTURE_2D,s->empty_map);
  glActiveTexture(GL_TEXTURE7);glBindTexture(GL_TEXTURE_2D,s->empty_map);
 }
 /* Keep sampler formats, filtering and mip state stable from the first
  * regional draw. Some GL drivers specialize shaders for sampler state. */
 if(lens==-2){
  glActiveTexture(GL_TEXTURE1);
  if(!s->empty_photo){
   const unsigned char blank[12]={0};
   glGenTextures(1,&s->empty_photo);glBindTexture(GL_TEXTURE_2D,s->empty_photo);
   glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
   glPixelStorei(GL_UNPACK_ALIGNMENT,1);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
   glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);glPixelStorei(GL_UNPACK_SKIP_ROWS,0);
   glTexImage2D(GL_TEXTURE_2D,0,GL_RGB,2,2,0,GL_RGB,GL_UNSIGNED_BYTE,blank);
   glTexImage2D(GL_TEXTURE_2D,1,GL_RGB,1,1,0,GL_RGB,GL_UNSIGNED_BYTE,blank);
   flight_filter();
   if(SDL_GL_ExtensionSupported("GL_ARB_texture_float")){
    const float zero[9]={0};
    for(int i=0;i<2;i++)if(!s->survey_delta[i]){
     glActiveTexture(GL_TEXTURE6+i);
     glGenTextures(1,&s->survey_delta[i]);glBindTexture(GL_TEXTURE_2D,s->survey_delta[i]);
     glTexImage2D(GL_TEXTURE_2D,0,GL_LUMINANCE32F_ARB,3,3,0,GL_LUMINANCE,GL_FLOAT,zero);
     glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
     glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
    }
   }
   glPopClientAttrib();
  }else glBindTexture(GL_TEXTURE_2D,s->empty_photo);
  /* Indoor labels are in the static mesh. The separate aerial pass
     rebinds unit 1 per tile, so no extra mobile sampler is required. */
  if(s->product_tags && s->room_frame[3]>0){
   glActiveTexture(GL_TEXTURE1);glBindTexture(GL_TEXTURE_2D,s->product_tags);
  }
 }
 glActiveTexture(GL_TEXTURE0);
 float roll=aircraft && (aircraft[0]==2.f || aircraft[0]==9.f)?55.f*aircraft[1]:0.f;
 if(front && !mirror)roll=-s->bank_angle*cosf(aircraft[5]);
 if(aircraft && (aircraft[0]==13.f || aircraft[0]==14.f || aircraft[0]==16.f))roll=.4f*s->bank_angle;
 float cb=cosf(roll*.017453293f),sb=sinf(roll*.017453293f);
 glUniform1i(glGetUniformLocation(s->rainier_program,"underwater"),aircraft && aircraft[0]==15.f);
 /* Light from the nearest active police light bar. The pose also
  * drives the lens colour on the vehicle. Keep flashes on this level. */
 float beacon[4]={0},nearest=90.f;
 if(rich_light && lens==-2)for(unsigned i=0;i<market_count;i++){
  const float *car=market+i*9;
  if(car[0]!=9.f || car[5]<0.f || fabsf(car[2]-eye)>4.f)continue;
  float range=hypotf(car[1]-east,car[3]-north);
  if(range>=nearest)continue;
  nearest=range;
  beacon[0]=car[1]-east;beacon[1]=car[2]+1.6f-eye;beacon[2]=car[3]-north;
  beacon[3]=(car[5]<.5f?1.f:-1.f)*(1.f-.65f*daylight)*fminf(1.f,(90.f-range)/20.f);
 }
 glUniform4fv(glGetUniformLocation(s->rainier_program,"beacon"),1,beacon);
 glUniform4fv(glGetUniformLocation(s->rainier_program,"roomFrame"),1,s->room_frame);
 if(s->room_frame[3]>0){
  glUniform4fv(glGetUniformLocation(s->rainier_program,"roomAxis"),1,s->room_frame+4);
  glUniform1i(glGetUniformLocation(s->rainier_program,"roomCount"),s->room_count);
  if(s->room_count)glUniform4fv(glGetUniformLocation(s->rainier_program,"roomBlocks[0]"),s->room_count,&s->room_blocks[0][0]);
 }
 /* The ordinary RGBA fallback changes both format and filtering when
  * the first power fault arrives. Drivers can then recompile every
  * terrain variant in the same frame. Start with one dark circuit. */
 if(!s->circuit){
  static const unsigned char clear[256*256]={0};
  pocket_scene_circuit(s,clear,sizeof(clear));
 }
 glActiveTexture(GL_TEXTURE8);glBindTexture(GL_TEXTURE_2D,s->circuit);
 pavement_lighting(s,east,north,daylight);
 glActiveTexture(GL_TEXTURE0);
 glUniform1i(glGetUniformLocation(s->rainier_program,"faultCount"),s->fault_count);
 if(s->fault_count)glUniform2fv(glGetUniformLocation(s->rainier_program,"faults[0]"),s->fault_count,s->faults[0]);
 glUniform1i(glGetUniformLocation(s->rainier_program,"streetLampCount"),s->street_lamp_count);
 if(s->street_lamp_count)glUniform4fv(glGetUniformLocation(s->rainier_program,"streetLamps[0]"),s->street_lamp_count,&s->street_lamps[0][0]);
 glUniform1i(glGetUniformLocation(s->rainier_program,"headlampCount"),s->headlamp_count);
 if(s->headlamp_count)glUniform4fv(glGetUniformLocation(s->rainier_program,"headlights[0]"),2*s->headlamp_count,&s->headlamps[0][0]);
 int near_market=rich_light && lens==-2 && s->market_glow && hypotf(east-s->market_lamps[0],north-s->market_lamps[2])<150.f;
 glUniform1i(glGetUniformLocation(s->rainier_program,"marketNear"),near_market);
 if(near_market)glUniform3fv(glGetUniformLocation(s->rainier_program,"marketLamps"),4,s->market_lamps);
 glUniform3f(glGetUniformLocation(s->rainier_program,"waterEye"),east,eye,north);
 glUniform1f(glGetUniformLocation(s->rainier_program,"daylight"),daylight);
 int sheltered=(weather&8)||tunnel;weather&=7;
 const float clouds[]={0.f,.45f,.73f,.96f,.89f,1.f,.84f,0.f};
 const float haze[]={.000008f,.00018f,.00013f,.000045f,.0019f,.00055f,.00036f,.000008f};
 const GLfloat sun[]={-cosf(sun_angle),.13f+.83f*daylight,-sinf(sun_angle),0.f};
 float inv=1.f/sqrtf(1.f+sun[1]*sun[1]);
 glUniform3f(glGetUniformLocation(s->rainier_program,"sunWorld"),sun[0]*inv,sun[1]*inv,sun[2]*inv);
 glUniform1i(glGetUniformLocation(s->rainier_program,"richLight"),rich_light);
 glUniform1f(glGetUniformLocation(s->rainier_program,"overcast"),fminf(1.f,clouds[weather]+.20f*s->marine_fog));
 glUniform1i(glGetUniformLocation(s->rainier_program,"weatherKind"),weather);
 glUniform1f(glGetUniformLocation(s->rainier_program,"waterTime"),age);
 glMatrixMode(GL_PROJECTION);glPushMatrix();glLoadIdentity();
 /* 58 degree vertical FOV; target texture row zero is the upper screen row. */
 double half=mirror?.2*.32:.2*.5543/fmaxf(1.f,focal),wide=half*w/h;
 float far_clip=mirror?150.f:lens<0?330000.f:85000.f;
 double jx=mirror?0.:2*wide*jitter[0],jy=mirror?0.:-2*half*jitter[1];
 glFrustum(-wide+jx,wide+jx,half+jy,-half+jy,.2,far_clip);
 glMatrixMode(GL_MODELVIEW);glPushMatrix();glLoadIdentity();
 glRotatef(roll,0,0,1);glScalef(1,1,-1);glRotatef(-pitch*57.29578f,1,0,0);glRotatef(-yaw*57.29578f,0,1,0);
 if(advanced && !mirror)glGetFloatv(GL_MODELVIEW_MATRIX,view);
 /* Leave the rotation on the stack. Local actor transforms can subtract
  * the camera before rotation, just like the terrain vertex shader. */
 glPushMatrix();glTranslatef(-east,-eye,-north);
 glEnableClientState(GL_VERTEX_ARRAY);glEnableClientState(GL_COLOR_ARRAY);
 glClientActiveTexture(GL_TEXTURE0);glDisableClientState(GL_TEXTURE_COORD_ARRAY);
 glVertexPointer(3,GL_FLOAT,7*sizeof(float),0);
 glColorPointer(4,GL_FLOAT,7*sizeof(float),(const void *)(3*sizeof(float)));
 GLint blend=glGetUniformLocation(s->rainier_program,"poseBlend");
 float density=lens<0?haze[weather]:.00042f+haze[weather]*3.f;
 if(weather==4 && lens==-2 && !sheltered)density=.011f;
 glUniform1f(glGetUniformLocation(s->rainier_program,"hazeDensity"),density+.0016f*s->marine_fog);
 glUniform1i(glGetUniformLocation(s->rainier_program,"camp"),camp&3);
 glUniform4f(glGetUniformLocation(s->rainier_program,"supplies"),(camp>>2)&1,(camp>>3)&1,(camp>>4)&1,(camp>>5)&1);
 glUniform1i(glGetUniformLocation(s->rainier_program,"season"),season);
 glUniform1i(glGetUniformLocation(s->rainier_program,"winterSnowCover"),winter_snow_cover);
 glUniform1f(glGetUniformLocation(s->rainier_program,"originY"),originY);
 glUniform3f(glGetUniformLocation(s->rainier_program,"picked"),picked&1,(picked>>1)&1,(picked>>2)&1);
 glUniform1f(glGetUniformLocation(s->rainier_program,"waterTime"),age);
 glActiveTexture(GL_TEXTURE3);glBindTexture(GL_TEXTURE_2D,s->sound_water?s->sound_water:s->empty_map);
 float wake_gain=0.f;
 for(unsigned i=0;i<market_count;i++){
  const float *p=market+9*i;
  if((int)p[0]!=8 || p[7]==0.f)continue;
  float angle=p[4]*.017453293f,sign=p[7]<0.f?-1.f:1.f;
  float dx=sign*sinf(angle),dz=sign*cosf(angle);
  glUniform4f(glGetUniformLocation(s->rainier_program,"wakeFrame"),p[1]-p[5]*dx,p[3]-p[5]*dz,dx,dz);
  wake_gain=fabsf(p[7]);break;
 }
 glUniform1f(glGetUniformLocation(s->rainier_program,"wakeGain"),wake_gain);
 glActiveTexture(GL_TEXTURE0+10);
 if(!s->foliage){
  s->foliage=forest_masks();
  if(!s->foliage){glActiveTexture(GL_TEXTURE0);return SDL_SetError("Could not prepare foliage");}
 }
 glBindTexture(GL_TEXTURE_2D,s->foliage);
 glActiveTexture(GL_TEXTURE4);glBindTexture(GL_TEXTURE_2D,s->ground_maps[0]?s->ground_maps[0]:s->empty_map);
 glActiveTexture(GL_TEXTURE5);glBindTexture(GL_TEXTURE_2D,s->ground_maps[1]?s->ground_maps[1]:s->empty_map);
 glActiveTexture(GL_TEXTURE2);glBindTexture(GL_TEXTURE_2D,s->market_materials?s->market_materials:s->empty_map);
 glActiveTexture(GL_TEXTURE0);
 GLint photo_area=glGetUniformLocation(s->rainier_program,"photoArea");
 glUniform3f(photo_area,0,0,0);
 glUniform1i(glGetUniformLocation(s->rainier_program,"excavationCount"),s->excavation_count);
 if(s->excavation_count)
  glUniform4fv(glGetUniformLocation(s->rainier_program,"excavations"),s->excavation_count,s->excavations[0]);
 glUniform1i(glGetUniformLocation(s->rainier_program,"openingCount"),s->opening_count);
 if(s->opening_count){
  glUniform4fv(glGetUniformLocation(s->rainier_program,"openingFrames"),s->opening_count,s->opening_frames[0]);
  glUniform4fv(glGetUniformLocation(s->rainier_program,"openingSections"),s->opening_count,s->opening_sections[0]);
  glUniform4fv(glGetUniformLocation(s->rainier_program,"openingWidths"),s->opening_count,s->opening_widths[0]);
  glUniform4fv(glGetUniformLocation(s->rainier_program,"openingBounds"),1,s->opening_bounds);
 }
 glUniform1i(glGetUniformLocation(s->rainier_program,"runwayCount"),s->runway_count);
 glUniform4fv(glGetUniformLocation(s->rainier_program,"runwayFrames"),s->runway_count,s->runway_frames[0]);
 glUniform2fv(glGetUniformLocation(s->rainier_program,"runwaySizes"),s->runway_count,s->runway_sizes[0]);
 if(s->areas_dirty&1){
  glUniform3fv(glGetUniformLocation(s->rainier_program,"flightAreas[0]"),111,s->flight_areas[0]);
  s->areas_dirty&=~1u;
 }
 float stretch=.55f+2.3f*(1.f-daylight);
 glUniform2f(glGetUniformLocation(s->rainier_program,"shadeCenter"),center_x,center_z);
 glUniform1f(glGetUniformLocation(s->rainier_program,"hiddenPlane"),aircraft && aircraft[0]==2.f?.310f:aircraft && aircraft[0]==9.f?.311f:0.f);
 glUniform1i(glGetUniformLocation(s->rainier_program,"regional"),lens==-2?2:lens<0);
 if(shadows){
  if(!s->rainier_shadow)glGenTextures(1,&s->rainier_shadow);
  glBindTexture(GL_TEXTURE_2D,s->rainier_shadow?s->rainier_shadow:s->empty_map);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
  int canopy_size=lens<0?512:1024;
  /* SDL texture updates can leave a row pitch for a different image. */
  glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);
  glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
  glPixelStorei(GL_UNPACK_ALIGNMENT,1);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
  glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);glPixelStorei(GL_UNPACK_SKIP_ROWS,0);
  if(lens==-2){
   glTexImage2D(GL_TEXTURE_2D,0,GL_RGB,1280,1536,0,GL_RGB,GL_UNSIGNED_BYTE,shadows);
   glGenerateMipmap(GL_TEXTURE_2D);
   glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR_MIPMAP_LINEAR);
  }else glTexImage2D(GL_TEXTURE_2D,0,GL_LUMINANCE,canopy_size,canopy_size,0,GL_LUMINANCE,GL_UNSIGNED_BYTE,shadows);
  glPopClientAttrib();
 }else glBindTexture(GL_TEXTURE_2D,s->rainier_shadow?s->rainier_shadow:s->empty_map);
 glUniform1i(glGetUniformLocation(s->rainier_program,"highDetail"),high);
 glUniform1i(glGetUniformLocation(s->rainier_program,"animal"),0);
 glUniform1f(blend,0.f);
 GLint roadbed_pass=glGetUniformLocation(s->rainier_program,"roadbedPass");
 glUniform1i(roadbed_pass,0);
 glUniform3fv(glGetUniformLocation(s->rainier_program,"roadbedArea"),1,s->roadbed_area);
 GLint fit_baked=glGetUniformLocation(s->rainier_program,"fitBaked");
 if(lens==-2){
  glUniform1f(glGetUniformLocation(s->rainier_program,"fineSamples"),s->flight_columns[110]);
  glUniform1f(glGetUniformLocation(s->rainier_program,"mediumSamples"),s->flight_columns[109]);
  glActiveTexture(GL_TEXTURE6);glBindTexture(GL_TEXTURE_2D,s->survey_delta[0]?s->survey_delta[0]:s->empty_map);
  glActiveTexture(GL_TEXTURE7);glBindTexture(GL_TEXTURE_2D,s->survey_delta[1]?s->survey_delta[1]:s->empty_map);glActiveTexture(GL_TEXTURE0);
  glUniform3fv(glGetUniformLocation(s->rainier_program,"mediumWindow"),1,s->survey_window[0]);
  glUniform3fv(glGetUniformLocation(s->rainier_program,"fineWindow"),1,s->survey_window[1]);
  glUniform1i(fit_baked,s->survey_window[0][2]>0 || s->survey_window[1][2]>0);
 }
 /* Discard batches behind the dashboard before vertex processing.
  * Retain a generous guard band for subpixel jitter and post-filtering. */
 float bottom=crop?fminf(1.f,2.f*(drawn_rows+4)/rh-1.f):1.f;
 /* Dense fog and the downpour skyline share the colour of distant
  * surfaces. Beyond seven optical depths less than 0.1% remains.
  * Only cull whole batches. Keep projection and history depth unchanged. */
 float draw_distance=far_clip;
 if((weather==4 || (weather==5 && front)) && lens==-2 && !photo && !(aircraft && aircraft[0]==15.f))
  draw_distance=fminf(far_clip,7.f/density);
 /* Cover both temporal samples at the edges of clipped strips. */
 struct river_frustum frustum=river_frustum_build(east,eye,north,yaw,pitch,cb,sb,
     (float)((wide+fabs(jx))/.2),(float)((half+fabs(jy))/.2),bottom,draw_distance);
 if(s->timer.requested)frustum.probe=&s->timer;
 /* Only our own unmultisampled High target has a known sample pattern.
  * The inverted projection puts the first row at the top of the canvas. */
 struct river_raster raster={view,camera,{rw*(.5-jitter[0]),rh*(.5-jitter[1])},
                             {.1*rw/wide,-.1*rh/half}};
 if(direct_target && lens==-2)frustum.raster=&raster;
 /* Cull only baked detail below one rendered pixel.
  * Zoom, resolution and camera pitch all affect its projected size. */
 if(front && !mirror && lens==-2){
  /* Perspective magnifies a depth change towards the corners. */
  double corner=sqrt(1.+(wide*wide+half*half)/(.2*.2));
  frustum.detail_scale=(float)(.10*rh*corner/half);
 }
 float padding=fmaxf(s->survey_extent[0],s->survey_extent[1]);
 /* An enclosed bore supplies its own complete road and lining mesh. */
 int exterior=lens!=-2 || omit_first || omit_end!=terrain_count;
 if(exterior && lens==-2 && s->coverage_changed)refresh_ground_coverage(s);
 glClientActiveTexture(GL_TEXTURE1);
 if(s->survey_anchors && lens==-2){
  glBindBuffer(GL_ARRAY_BUFFER,s->survey_anchors);
  glTexCoordPointer(2,GL_SHORT,0,0);glEnableClientState(GL_TEXTURE_COORD_ARRAY);
  glBindBuffer(GL_ARRAY_BUFFER,s->rainier_buffer);
 }else{
  glDisableClientState(GL_TEXTURE_COORD_ARRAY);glMultiTexCoord2f(GL_TEXTURE1,-32768.f,0.f);
 }
 glClientActiveTexture(GL_TEXTURE0);
 if(s->land_saved)glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,s->land_indices);
 if(!mirror){s->rainier_marks[3]=SDL_GetPerformanceCounter();river_timer_pass(&s->timer,RIVER_TERRAIN);}
 if(exterior && lens==-2 && !mirror && !near_market && !(winter_snow_cover && season==2)
    && !(aircraft && aircraft[0]==15.f) && s->ground_blocks && s->river_blocks){
  GLuint p=s->distant_ground;
  glUseProgram(p);
  glUniform3f(glGetUniformLocation(p,"waterEye"),east,eye,north);
  glUniform3f(glGetUniformLocation(p,"sunWorld"),sun[0]*inv,sun[1]*inv,sun[2]*inv);
  glUniform1f(glGetUniformLocation(p,"daylight"),daylight);
  glUniform1f(glGetUniformLocation(p,"overcast"),fminf(1.f,clouds[weather]+.2f*s->marine_fog));
  glUniform1f(glGetUniformLocation(p,"hazeDensity"),density+.0016f*s->marine_fog);
  glUniform2f(glGetUniformLocation(p,"shadeCenter"),center_x,center_z);
  glUniform3fv(glGetUniformLocation(p,"roadbedArea"),1,s->roadbed_area);
  if(s->areas_dirty&2){
   glUniform3fv(glGetUniformLocation(p,"flightAreas[0]"),111,s->flight_areas[0]);
   s->areas_dirty&=~2u;
  }
  glUniform1i(glGetUniformLocation(p,"soundWater"),3);
  frustum.ground=s;frustum.distant=1;
  unsigned end=s->ground_blocks*RIVER_BATCH;
  if(end>terrain_count)end=terrain_count;
  if(omit_first)s->skipped_ground_triangles+=river_draw_batches(s->river_blocks,padding,omit_first<end?omit_first:end,0,&frustum,s->land_saved,RIVER_BATCH);
  unsigned start=omit_end?omit_end:water_count;
  if(end>start)s->skipped_ground_triangles+=river_draw_batches(s->river_blocks,padding,end,start,&frustum,s->land_saved,RIVER_BATCH);
  glUseProgram(s->rainier_program);
  frustum.distant=0;
 }
 if(omit_end)s->skipped_ground_triangles+=river_draw_batches(s->river_blocks,padding,omit_first,0,&frustum,s->land_saved,RIVER_BATCH);
 if(omit_end<terrain_count)s->skipped_ground_triangles+=river_draw_batches(s->river_blocks,padding,terrain_count,omit_end?omit_end:water_count,&frustum,s->land_saved,RIVER_BATCH);
 if(!mirror){s->rainier_marks[4]=SDL_GetPerformanceCounter();river_timer_pass(&s->timer,RIVER_CITY);}
 frustum.ground=NULL;frustum.raster=NULL;
 if(s->land_saved)glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,s->rainier_indices);
 glClientActiveTexture(GL_TEXTURE1);glDisableClientState(GL_TEXTURE_COORD_ARRAY);glClientActiveTexture(GL_TEXTURE0);
 glUniform1i(fit_baked,0);
 /* Draw the opaque street and building tiles first. Their depth rejects
  * covered aerial imagery before the expensive ground shading. Keep
  * the street surface on depth ties, including at the far plane. */
 if(exterior && lens==-2)draw_crowns(s,&frustum);
 if(grove_count && grove_count==s->rainier_grove_count){
  glBindBuffer(GL_ARRAY_BUFFER,s->rainier_grove);
  glVertexPointer(3,GL_FLOAT,7*sizeof(float),0);
  glColorPointer(4,GL_FLOAT,7*sizeof(float),(const void *)(3*sizeof(float)));
  river_draw_batches(s->grove_blocks,0,grove_count,0,&frustum,0,CITY_BATCH);
  glBindBuffer(GL_ARRAY_BUFFER,s->rainier_buffer);
 }
 /* Streaming dithers use the same canvas pixels in both target paths. */
 glUniform2f(glGetUniformLocation(s->rainier_program,"cityOrigin"),x-vx,y-vy);
 GLint city_fade=glGetUniformLocation(s->rainier_program,"cityFade");
 Uint32 city_now=s->city_clock;
 float last_fade=0.f;
 const float city_eye[]={east,eye,north};
 for(unsigned i=0;i<s->city_draw_count;i++){
  struct city_tile *tile=&s->city_tiles[s->city_draw_slots[i]];
  if(!tile->count || river_outside_view(&frustum,&tile->extent,0))continue;
  float fade=city_coverage(tile,city_now);
  if(fade<=-1.f)continue;
  if(fade!=last_fade){glUniform1f(city_fade,fade);last_fade=fade;}
  city_bind_mesh(tile);
  if(tile->saved)glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,tile->buffer);
  frustum.retiring_eye=fade<0.f?city_eye:NULL;
  river_draw_batches(tile->bounds,0,tile->count,0,&frustum,tile->saved,CITY_BATCH);
  if(tile->saved)glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,s->rainier_indices);
 }
 frustum.retiring_eye=NULL;
 if(last_fade!=0.f){glUniform1f(city_fade,0.f);last_fade=0.f;}
 glBindBuffer(GL_ARRAY_BUFFER,s->rainier_buffer);
 glDepthFunc(GL_LESS);
 if(!mirror){s->rainier_marks[5]=SDL_GetPerformanceCounter();river_timer_pass(&s->timer,RIVER_AERIAL);}
 int roadbed_visible=exterior && lens==-2 && s->roadbed_count && !river_outside_view(&frustum,&s->roadbed_bounds,0);
 /* A photo enclosing the entire bake also owns its base-pass pixels. Draw
  * the roadbed only for that photo and any finer partial overlaps. */
 int roadbed_priority=INT_MAX;
 if(roadbed_visible){
  for(int slot=0;slot<111;slot++){
   const float *a=s->flight_areas[slot];
   if(s->flight_count[slot] && flight_priority(slot)<roadbed_priority &&
      fabsf(a[0]-s->roadbed_area[0])+s->roadbed_area[2]<=a[2] &&
      fabsf(a[1]-s->roadbed_area[1])+s->roadbed_area[2]<=a[2])roadbed_priority=flight_priority(slot);
  }
  if(roadbed_priority==INT_MAX)river_draw_roadbed(s,&frustum,roadbed_pass,1);
 }
 if(exterior && lens==-2){
  /* This surface is independent of all terrain and imagery LODs. */
  GLint coast_pass=glGetUniformLocation(s->rainier_program,"coastPass");
  glUniform1i(coast_pass,1);glPushAttrib(GL_CURRENT_BIT);
  glColor4f(.06f,.21f,.24f,.195f);
  glBegin(GL_QUADS);
  for(int row=0;row<16 && s->sound_water;row++)for(int col=0;col<16;col++){
   if(!(s->sea_columns[row]&(1u<<col)))continue;
   int x=col*8192-65536,z=row*8192-49152;
   struct river_bounds cell={.center={x+4096,0,z+4096},.extent={4096,0,4096}};
   if(river_outside_view(&frustum,&cell,0))continue;
   glVertex3f(x,0,z);glVertex3f(x,0,z+8192);
   glVertex3f(x+8192,0,z+8192);glVertex3f(x+8192,0,z);
  }
  glEnd();
  glPopAttrib();glUniform1i(coast_pass,0);
  glActiveTexture(GL_TEXTURE1);
  GLint photo_slot=glGetUniformLocation(s->rainier_program,"photoSlot");
  GLint check_photo=glGetUniformLocation(s->rainier_program,"checkPhotoCoverage");
  /* Flight photos draw after baked streets. Bias the terrain fill back so
   * depth ties at low viewing angles preserve pavement and lane paint. */
  glPushAttrib(GL_POLYGON_BIT);glEnable(GL_POLYGON_OFFSET_FILL);glPolygonOffset(1.f,1.f);
  for(unsigned slot=0;slot<111;slot++){
   if(!s->flight_count[slot])continue;
   const float *area=s->flight_areas[slot];
   float reach=area[2]+s->roadbed_area[2];
   int roadbed_photo=roadbed_visible && flight_priority(slot)<=roadbed_priority && fabsf(area[0]-s->roadbed_area[0])<reach && fabsf(area[1]-s->roadbed_area[1])<reach;
   if(!roadbed_photo && river_outside_view(&frustum,&s->flight_bounds[slot],0))continue;
   unsigned columns=s->flight_columns[slot],rows=s->flight_rows[slot];
   struct flight_grid_cut *cut=&s->flight_cuts[slot];
   if(cut->dirty)flight_cut_grid(s,slot);
   s->skipped_photo_triangles+=2*cut->covered;
   if(columns && cut->covered==(columns-1)*(rows-1)){
    s->skipped_photo_triangles+=(s->flight_count[slot]-columns*rows)/3;
    continue;
   }
   glBindTexture(GL_TEXTURE_2D,s->flight_photo[slot]);
   glUniform1i(photo_slot,(GLint)slot);
   glUniform3f(photo_area,s->flight_areas[slot][0],s->flight_areas[slot][1],2*s->flight_areas[slot][2]);
   glBindBuffer(GL_ARRAY_BUFFER,s->flight_mesh[slot]);
   glVertexPointer(3,GL_FLOAT,7*sizeof(float),0);
   glColorPointer(4,GL_FLOAT,7*sizeof(float),(const void *)(3*sizeof(float)));
   glUniform1i(check_photo,cut->overlaps);
   if(columns){
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,s->grid_indices[columns]);
    if(cut->count || columns>=65)draw_survey_grid(&frustum,&s->flight_bounds[slot],cut,columns,rows);
    else glDrawElements(GL_TRIANGLE_STRIP,(2*columns+2)*(rows-1),GL_UNSIGNED_SHORT,0);
    unsigned surface=columns*rows;
    if((unsigned)s->flight_count[slot]>surface)glDrawArrays(GL_TRIANGLES,surface,s->flight_count[slot]-surface);
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,s->rainier_indices);
   }else s->skipped_photo_triangles+=river_draw_batches(cut->blocks,0,s->flight_count[slot],0,&frustum,0,RIVER_BATCH);
   if(roadbed_photo){
    /* Underwater shading returns before the photo discard. */
    frustum.photo=aircraft && aircraft[0]==15.f?NULL:area;
    river_draw_roadbed(s,&frustum,roadbed_pass,2);
    frustum.photo=NULL;
   }
  }
  glPopAttrib();
  glUniform3f(photo_area,0,0,0);
  glActiveTexture(GL_TEXTURE0);glBindBuffer(GL_ARRAY_BUFFER,s->rainier_buffer);
  glVertexPointer(3,GL_FLOAT,7*sizeof(float),0);
  glColorPointer(4,GL_FLOAT,7*sizeof(float),(const void *)(3*sizeof(float)));
 }
 glDepthFunc(GL_LEQUAL);
 if(!mirror){s->rainier_marks[6]=SDL_GetPerformanceCounter();river_timer_pass(&s->timer,RIVER_GLASS_SKY);}
 /* Shade the visible sky after opaque scenery. The sky vertex branch
  * consumes clip coordinates directly, independent of the camera matrix. */
 GLuint atmos=s->atmosphere;
 glUseProgram(atmos);
 glUniform2f(glGetUniformLocation(atmos,"cityOrigin"),x-vx,y-vy);
 GLint sky_pass=glGetUniformLocation(atmos,"skyPass");
 glUniform1i(sky_pass,1);
 glUniform4f(glGetUniformLocation(atmos,"skyCamera"),yaw,pitch,(float)w/h,mirror?.32f:.5543f/fmaxf(1.f,focal));
 glUniform2f(glGetUniformLocation(atmos,"bankCS"),cb,sb);
 glUniform1i(glGetUniformLocation(atmos,"underwater"),aircraft && aircraft[0]==15.f);
 glUniform1i(glGetUniformLocation(atmos,"marketNear"),near_market);
 if(near_market)glUniform3fv(glGetUniformLocation(atmos,"marketLamps"),4,s->market_lamps);
 glUniform3f(glGetUniformLocation(atmos,"waterEye"),east,eye,north);
 glUniform1f(glGetUniformLocation(atmos,"daylight"),daylight);
 glUniform1f(glGetUniformLocation(atmos,"overcast"),fminf(1.f,clouds[weather]+.2f*s->marine_fog));
 glUniform1i(glGetUniformLocation(atmos,"weatherKind"),weather);
 glUniform1f(glGetUniformLocation(atmos,"waterTime"),age);
 glUniform1i(glGetUniformLocation(atmos,"richLight"),rich_light);
 glUniform3f(glGetUniformLocation(atmos,"sunWorld"),sun[0]*inv,sun[1]*inv,sun[2]*inv);
 glUniform4f(glGetUniformLocation(atmos,"poolFrame"),0,0,0,daylight<.66f && s->city_draw_count?s->skyglow:0.f);
 glDepthRange(0.,1.);
 glDepthMask(GL_FALSE);
 glBegin(GL_TRIANGLE_STRIP);
 glVertex3f(-1,-1,1);glVertex3f(1,-1,1);glVertex3f(-1,1,1);glVertex3f(1,1,1);
 glEnd();
 glDepthRange(0.,.99998);glUniform1i(sky_pass,0);
 glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
 /* Keep glass on the sky reflection shader. Switch once for all the
  * lights and keep the existing fades, grid outages and solar fixtures. */
 for(int lights=0;lights<=(lens==-2 && daylight<.66f);lights++){
  GLint fade_uniform=glGetUniformLocation(atmos,"cityFade");
  if(lights){
   if(!mirror)river_timer_pass(&s->timer,RIVER_LIGHTS);
   GLuint p=s->city_lights;
   glUseProgram(p);
   glUniform3f(glGetUniformLocation(p,"waterEye"),east,eye,north);
   glUniform2f(glGetUniformLocation(p,"lightPixel"),2.f/rw,2.f/rh);
   glUniform1f(glGetUniformLocation(p,"daylight"),daylight);
   glUniform1f(glGetUniformLocation(p,"hazeDensity"),density+.0016f*s->marine_fog);
   glUniform1i(glGetUniformLocation(p,"circuit"),8);
   glUniform1i(glGetUniformLocation(p,"faultCount"),s->fault_count);
   if(s->fault_count)glUniform2fv(glGetUniformLocation(p,"faults[0]"),s->fault_count,s->faults[0]);
   glUniform2f(glGetUniformLocation(p,"cityOrigin"),x-vx,y-vy);
   fade_uniform=glGetUniformLocation(p,"cityFade");
  }
  last_fade=0.f;
  for(unsigned i=0;i<s->city_draw_count;i++){
   struct city_tile *tile=&s->city_tiles[s->city_draw_slots[i]];
   unsigned transparent=lights?tile->lights:tile->panes;
   if(!transparent || river_outside_view(&frustum,&tile->extent,0))continue;
   float fade=city_coverage(tile,city_now);
   if(fade<=-1.f)continue;
   if(fade!=last_fade){glUniform1f(fade_uniform,fade);last_fade=fade;}
   city_bind_mesh(tile);
   glDrawArrays(GL_TRIANGLES,tile->count-tile->saved+(lights?tile->panes:0),transparent);
  }
  if(last_fade!=0.f)glUniform1f(fade_uniform,0.f);
 }
 if(!mirror)river_timer_pass(&s->timer,RIVER_PASS_COUNT);
 glDepthMask(GL_TRUE);glDisable(GL_BLEND);
 glUseProgram(s->rainier_program);
 glBindBuffer(GL_ARRAY_BUFFER,s->rainier_buffer);
 if(high && na){
  glUseProgram(0);glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);
  for(unsigned i=0;i<na;i++){
   const struct rainier_animal *a=animals+i;if(a->shadow<=0)continue;
   float turn=a->heading*.01745329f,c=cosf(turn),sn=sinf(turn);
   glBegin(GL_TRIANGLE_FAN);glColor4f(.055f,.075f,.08f,.48f*daylight*(weather?.4f:1.f));glVertex3f(a->x,a->y+.018f,a->z);
   glColor4f(.055f,.075f,.08f,0.f);
   for(int j=0;j<=24;j++){
    float t=j*.2617994f,u=cosf(t)*a->shadow*.70f,v=sinf(t)*a->shadow*.27f;
    float dx=c*u+sn*v+cosf(sun_angle)*.22f*stretch*a->shadow,dz=-sn*u+c*v+sinf(sun_angle)*.22f*stretch*a->shadow;
    glVertex3f(a->x+dx,a->y+.018f+dx*a->slope_x+dz*a->slope_z,a->z+dz);
   }
   glEnd();
  }
  glDepthMask(GL_TRUE);glDisable(GL_BLEND);glUseProgram(s->rainier_program);
 }
 if(!mirror)s->rainier_marks[7]=SDL_GetPerformanceCounter();
 glUniform1i(glGetUniformLocation(s->rainier_program,"animal"),1);
 glEnableClientState(GL_TEXTURE_COORD_ARRAY);
 GLuint photo_query=0;
 if(photo && photo_animal>=0 && (unsigned)photo_animal<na)glGenQueries(1,&photo_query);
 for(unsigned i=0;i<na;i++){
  const struct rainier_animal *a=animals+i;
  size_t start=(size_t)(a->first-s->land_saved)*7*sizeof(float);
  glVertexPointer(3,GL_FLOAT,7*sizeof(float),(const void *)start);
  glColorPointer(4,GL_FLOAT,7*sizeof(float),(const void *)(start+3*sizeof(float)));
  glTexCoordPointer(3,GL_FLOAT,7*sizeof(float),(const void *)((size_t)(a->second-s->land_saved)*7*sizeof(float)));
  glUniform1f(blend,a->blend);
  glPushMatrix();glTranslatef(a->x,a->y,a->z);glRotatef(a->heading,0,1,0);
  if(photo_query && (int)i==photo_animal)glBeginQuery(GL_SAMPLES_PASSED,photo_query);
  glDrawElements(GL_TRIANGLES,(GLsizei)a->count,GL_UNSIGNED_INT,(const void *)((size_t)a->index*sizeof(unsigned)));
  if(photo_query && (int)i==photo_animal)glEndQuery(GL_SAMPLES_PASSED);
  glPopMatrix();
 }
 /* Shared family positions carry a standing pose and distinct coat colours. */
 glUseProgram(0);
 static const float coats[][3]={{.93f,.47f,.12f},{.12f,.66f,.67f},{.75f,.28f,.40f},
  {.42f,.48f,.81f},{.85f,.67f,.18f},{.50f,.63f,.27f},{.68f,.38f,.65f}};
 glPushAttrib(GL_LIGHTING_BIT|GL_FOG_BIT);
 if(weather==4){
  GLfloat fog[]={.095f+.585f*daylight,.13f+.67f*daylight,.20f+.66f*daylight,1.f};
  glEnable(GL_FOG);glFogi(GL_FOG_MODE,GL_EXP);glFogf(GL_FOG_DENSITY,density);glFogfv(GL_FOG_COLOR,fog);
 }
 const GLfloat ambient[]={.19f+.43f*daylight,.22f+.41f*daylight,.31f+.34f*daylight,1.f};
 glLightfv(GL_LIGHT0,GL_DIFFUSE,(GLfloat[]){1.f-.78f*clouds[weather],.90f,.77f,1.f});
 glLightfv(GL_LIGHT0,GL_POSITION,sun);glLightfv(GL_LIGHT0,GL_AMBIENT,ambient);
 for(unsigned i=0;i<nh;i++){
  const float *p=hikers+i*3,*coat=coats[i];
  glPushMatrix();glTranslatef(p[0],p[1],p[2]);
  market_person_draw(&s->people[i%2],0,12.5f+.45f*sinf(age*.57f+i*1.9f),coat,0.f,0,NULL,NULL,NULL,0);
  glPopMatrix();
 }
 glPopMatrix();
 if(market_count){
  if(!s->fleet_program){
   s->fleet_program=fleet_surface_program();
   if(s->fleet_program){s->fleet_finish=glGetUniformLocation(s->fleet_program,"finish");
    s->turn_lamps=glGetUniformLocation(s->fleet_program,"turnLamps");
    s->part_pass=glGetUniformLocation(s->fleet_program,"partPass");
    s->part_bounds=glGetUniformLocation(s->fleet_program,"partBounds");
    s->crush_axle=glGetUniformLocation(s->fleet_program,"crushAxle");
    s->wheel_turn=glGetUniformLocation(s->fleet_program,"wheelTurn");
    s->trailer_grade=glGetUniformLocation(s->fleet_program,"trailerGrade");}
  }
  if(s->fleet_program){
   glUseProgram(s->fleet_program);
   glUniform1f(glGetUniformLocation(s->fleet_program,"hazeDensity"),density);
   glUniform1f(glGetUniformLocation(s->fleet_program,"day"),daylight);
   glUseProgram(0);
  }
  market_people(s,market,market_count,weather,age,east,eye,north,rich_light,daylight,sun_angle,.1f*rh/half,density+.0016f*s->marine_fog,&frustum);
 }
 glPopAttrib();
 if(mirror){
  car_capture_mirror(s,x,y,w,h,slot,now);
  if(advanced)s->mirror_next=fabsf(aircraft[5])>.28f && slot?0:(slot+1)%3;
  glMatrixMode(GL_MODELVIEW);glPopMatrix();glMatrixMode(GL_PROJECTION);glPopMatrix();
  shadows=NULL; /* already uploaded for this frame */
  continue;
 }
 s->rainier_marks[8]=SDL_GetPerformanceCounter();
 glPushMatrix();glTranslatef(-east,-eye,-north);
 if(s->winch_visible){
  glPushAttrib(GL_ENABLE_BIT|GL_CURRENT_BIT|GL_LINE_BIT);
  glDisable(GL_LIGHTING);glDisable(GL_TEXTURE_2D);glEnable(GL_DEPTH_TEST);
  glColor3f(.33f,.30f,.23f);glLineWidth(2.f);glBegin(GL_LINES);
  glVertex3fv(s->winch_line);glVertex3fv(s->winch_line+3);glEnd();
  glPopAttrib();
 }
 /* Blend the river over opaque bed, fish and banks. Depth testing leaves
    a breaching fish above the surface and hides water behind shore rocks. */
 if(water_count){
  glUseProgram(s->rainier_program);
  glUniform1i(glGetUniformLocation(s->rainier_program,"animal"),0);
  glUniform3f(glGetUniformLocation(s->rainier_program,"waterEye"),east,eye,north);
  glUniform1f(blend,0.f);glDisableClientState(GL_TEXTURE_COORD_ARRAY);
  glVertexPointer(3,GL_FLOAT,7*sizeof(float),0);
  glColorPointer(4,GL_FLOAT,7*sizeof(float),(const void *)(3*sizeof(float)));
  glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
  glDrawArrays(GL_TRIANGLES,0,(GLsizei)water_count);
  glDisable(GL_BLEND);glUseProgram(0);
 }
 if(ripple && !weather && (season==0 || season==3) && daylight>.35f && fmodf(age,17.f)>=.8f && fmodf(age,17.f)<3.f){
  glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);
  for(int ring=0;ring<3;ring++){
   float phase=(fmodf(age,17.f)-.8f-ring*.18f)/1.8f;
   if(phase<0 || phase>1)continue;
   float r=.12f+phase*.96f;
   glColor4f(.74f,.90f,.87f,.72f*(1.f-phase));glLineWidth(1.5f);glBegin(GL_LINE_LOOP);
   for(int j=0;j<40;j++){float a=j*.1570796f;glVertex3f(ripple[0]+r*cosf(a),ripple[1],ripple[2]+r*sinf(a));}
   glEnd();
  }
  glDepthMask(GL_TRUE);glDisable(GL_BLEND);
 }
 glPopMatrix();
 if(rich_light && !sheltered)headlight_scatter(s,weather,daylight,east,eye,north);
 /* Wrap rain through a world-aligned volume around the eye. */
 if(!sheltered && (weather==2 || weather==5 || weather==6)){
  glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);
  int snow=weather==6,heavy=weather==5;
  glLineWidth(1.f);glPointSize(2.f);
  if(snow)glColor4f(.90f,.94f,1.f,.81f);else glColor4f(.55f,.68f,.76f,.25f+.16f*daylight);
  glBegin(snow?GL_POINTS:GL_LINES);
  for(int k=0;k<(heavy?420:snow?240:160);k++){
   float drift=snow?.38f*sinf(age+k):0.f;
   float dx=k*7.937f+age*(heavy?2.4f:.9f)+drift-east,dz=k*k*.231f-north,dy=k*3.831f-age*(snow?1.2f:heavy?10.f:6.f)-eye;
   float px=dx-12.f*floorf(dx/12.f)-6.f,pz=dz-12.f*floorf(dz/12.f)-6.f;
   float py=dy-9.f*floorf(dy/9.f)-3.f;
   glVertex3f(px,py,pz);
   if(!snow)glVertex3f(px+(heavy?.09f:.033f),py-(heavy?.32f:.22f),pz);
  }
  glEnd();glPointSize(1.f);glDepthMask(GL_TRUE);glDisable(GL_BLEND);
 }
 glTranslatef(-east,-eye,-north);
 /* A hatch hangs over the trout pool during clear, mild daylight. */
 if(ripple && !weather && (season==0 || season==3) && daylight>.35f){
  glColor3f(.58f,.55f,.40f);glBegin(GL_TRIANGLES);
  for(int k=0;k<24;k++){
   float t=age*(.85f+.08f*(k%5))+k;
   float px=ripple[0]+1.5f*sinf(t*.64f+k),pz=ripple[2]+cosf(t*.71f+k);
   float py=ripple[1]+.12f+.18f*(1.f+sinf(t*1.6f));
   glVertex3f(px-.013f,py,pz);glVertex3f(px+.015f,py+.023f,pz);glVertex3f(px,py-.012f,pz+.011f);
  }
  glEnd();
 }
 if(marker){
  glColor3f(.94f,.75f,.40f);glLineWidth(2.f);glBegin(GL_LINE_LOOP);
  for(int j=0;j<32;j++){float a=j*.19634954f;glVertex3f(marker[0]+.25f*cosf(a),marker[1],marker[2]+.25f*sinf(a));}
  glEnd();
 }
 int effects=rich_light && (high||lens<0);
 /* Reuse the scale pass for directional edge AA. Keep the emergency
  * resolution tier on a single bilinear sample. */
 if(!effects && rw!=w && resolution_step==2)effects=2;
 if(direct_target){
  glBindFramebuffer(GL_FRAMEBUFFER,canvas);
  /* Cropped cabin pixels aren't covered by the finish quad. The passenger
   * and held items use depth on the canvas after the scene is resolved. */
  if(crop && drawn_rows<h){
   glScissor(x,y+drawn_rows,w,h-drawn_rows);
   glClear(GL_COLOR_BUFFER_BIT);
  }
  glScissor(x,y,w,h);
  if(aircraft && (aircraft[0]==5.f || aircraft[0]==6.f || (front && aircraft[5]>.48f))){
   glDepthMask(GL_TRUE);glClear(GL_DEPTH_BUFFER_BIT);
  }
 }
 /* Restrict only the final filter. History and reflections still read
  * the same source, including the filter margin above the dashboard. */
 int first_row=0,end_row=crop?(int)fminf(h,ceilf(h*car_visible_height(aircraft,1.f))+10):h;
 if(crop && aircraft[5]==0.f){
  /* The opaque doors hide the lowest ends of the curved hood. */
  first_row=(int)fmaxf(0.f,floorf(h*.5f*(1.f-car_roof_edge))-2);
  end_row=(int)ceilf(h*car_visible_height(aircraft,car_door_edge))+2;
 }else if(!photo && aircraft && (aircraft[0]==2.f || aircraft[0]==9.f) && s->cockpit_panel &&
          s->cockpit_look_yaw==0.f && s->cockpit_look_pitch==0.f){
  /* Leave room for mip filtering at the instrument panel's brow. */
  float scale=instrument_scale(aircraft[0]==9.f,w,h);
  end_row=(int)fminf(h,ceilf(h-s->cockpit_opaque_rows*scale)+8);
 }
 if(first_row || end_row<h)glScissor(x,y+first_row,w,end_row-first_row);
 if(effects || rw!=w){
  river_timer_pass(&s->timer,RIVER_POST);
  river_finish(s,x,y,w,h,rw,rh,effects,advanced,direct_target,
    sheltered||tunnel?0.f:weather==5?1.f:weather==2?.56f:0.f,view,camera,jitter,sun,
    tunnel?0.f:daylight*inv*(1.f-clouds[weather]));
  river_timer_pass(&s->timer,RIVER_PASS_COUNT);
 }
 if(first_row || end_row<h)glScissor(x,y,w,h);
 if(photo){
  GLuint samples=0;
  if(photo_query){glGetQueryObjectuiv(photo_query,GL_QUERY_RESULT,&samples);glDeleteQueries(1,&photo_query);}
  if(!samples){photo=NULL;result=1;}
 }
 if(photo){
  glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);glPixelStorei(GL_PACK_ALIGNMENT,1);
  glPixelStorei(GL_PACK_ROW_LENGTH,0);glPixelStorei(GL_PACK_SKIP_PIXELS,0);glPixelStorei(GL_PACK_SKIP_ROWS,0);
  glReadPixels(x,y,w,h,GL_RGB,GL_UNSIGNED_BYTE,photo);glPopClientAttrib();
 }
 /* Screen-space trail markers: three berries and a pointer to the next stop. */
 if(aircraft)flight_equipment(s,aircraft,w,h,weather,age,daylight);
 glLoadIdentity();glMatrixMode(GL_PROJECTION);glLoadIdentity();glOrtho(0,w,0,h,-1,1);
 glUseProgram(0);glDisable(GL_DEPTH_TEST);
 float radius=(w<h?w:h)*.044f;
 if(lens>0){
  glColor3f(.94f,.92f,.76f);glLineWidth(2.f);
  glBegin(GL_LINES);
  glVertex2f(.5f*w-radius*.37f,.5f*h);glVertex2f(.5f*w+radius*.37f,.5f*h);
  glVertex2f(.5f*w,.5f*h-radius*.37f);glVertex2f(.5f*w,.5f*h+radius*.37f);
  glEnd();
  for(int k=0;k<4;k++){
   float cx=(k%2?.83f:.17f)*w,cy=(k/2?.75f:.25f)*h;
   glBegin(GL_LINE_STRIP);glVertex2f(cx+(k%2?-1:1)*radius,cy);
   glVertex2f(cx,cy);glVertex2f(cx,cy+(k/2?-1:1)*radius);glEnd();
  }
 }
 for(int i=0;i<4&&!lens;i++){
  float cx=i==3?w-radius*1.7f:radius*(1.35f+i*1.5f);
  float cy=i==3?h-radius*1.8f:radius*1.4f;
  float size=i==3?radius*1.3f:radius*.60f;
  glColor3f(.09f,.17f,.16f);
  for(int pass=0;pass<2;pass++){
   glBegin(GL_TRIANGLE_FAN);glVertex2f(cx,cy);
   for(int j=0;j<=24;j++){float a=j*6.2831853f/24.f;glVertex2f(cx+size*cosf(a),cy+size*sinf(a));}
   glEnd();
   if(i==3)break;
   size*=.76f;
   if(picked&(1<<i))glColor3f(.40f,.60f,.99f);else glColor3f(.56f,.61f,.61f);
  }
  if(i==3){
   glPushMatrix();glTranslatef(cx,cy,0);
   if(fed){
    glColor3f(.98f,.44f,.45f);
    glBegin(GL_TRIANGLE_FAN);glVertex2f(0,.76f*radius);
    for(int j=0;j<=32;j++){float a=j*6.2831853f/32.f;float sn=sinf(a);
     glVertex2f(radius*sn*sn*sn,-radius*(13*cosf(a)-5*cosf(2*a)-2*cosf(3*a)-cosf(4*a))/16.f);}
    glEnd();
   }else{
    glRotatef(direction*57.29578f,0,0,1);glColor3f(.98f,.85f,.42f);
    glBegin(GL_TRIANGLES);glVertex2f(0,-radius);glVertex2f(-radius*.68f,radius*.62f);glVertex2f(radius*.68f,radius*.62f);glEnd();
   }
   glPopMatrix();
  }
 }
 glMatrixMode(GL_MODELVIEW);
 glPopMatrix();glMatrixMode(GL_PROJECTION);glPopMatrix();
 }
done:
 glFramebufferRenderbuffer(GL_FRAMEBUFFER,GL_DEPTH_ATTACHMENT,GL_RENDERBUFFER,0);
 glUseProgram(previous_program);glBindRenderbuffer(GL_RENDERBUFFER,previous_depth);
 glPopClientAttrib();glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,previous_indices);glBindBuffer(GL_ARRAY_BUFFER,previous_buffer);glPopAttrib();
 river_timer_end(&s->timer);
 s->rainier_marks[9]=SDL_GetPerformanceCounter();
 return result;
}

static int river_image(void *ptr,int x,int y,int w,int h,int pw,int ph,const void *rgb,int fit){
 struct gpu_scene *s=ptr;
 if(!s||scene_target(s,s->canvas))return -1;
 if(rgb){
  if(pw<1||ph<1||pw>4096||ph>4096)return SDL_SetError("Invalid photo dimensions");
  SDL_Texture *image=SDL_CreateTexture(s->device,SDL_PIXELFORMAT_RGB24,SDL_TEXTUREACCESS_STATIC,pw,ph);
  if(!image)return -1;
  if(SDL_UpdateTexture(image,NULL,rgb,pw*3)){SDL_DestroyTexture(image);return -1;}
  SDL_SetTextureScaleMode(image,SDL_ScaleModeLinear);
  if(s->river_print)SDL_DestroyTexture(s->river_print);
  s->river_print=image;s->print_w=pw;s->print_h=ph;
 }
 if(!s->river_print)return -1;
 float scale=fminf((float)w/s->print_w,(float)h/s->print_h);
 SDL_Rect frame={x,y,w,h},dest={0,0,(int)(s->print_w*scale),(int)(s->print_h*scale)};
 if(!fit)return SDL_RenderCopy(s->device,s->river_print,NULL,&frame);
 dest.x=x+(w-dest.w)/2;dest.y=y+(h-dest.h)/2;
 SDL_SetRenderDrawColor(s->device,23,28,26,255);
 if(SDL_RenderFillRect(s->device,&frame))return -1;
 return SDL_RenderCopy(s->device,s->river_print,NULL,&dest);
}

int pocket_scene_river_photo(void *ptr,int x,int y,int w,int h,int pw,int ph,const void *rgb){
 return river_image(ptr,x,y,w,h,pw,ph,rgb,1);
}
int pocket_scene_river_map(void *ptr,int x,int y,int w,int h,int pw,int ph,const void *rgb){
 return river_image(ptr,x,y,w,h,pw,ph,rgb,0);
}

/* Heading-up driving inset. Segment endpoints are in local map pixels. */
int pocket_scene_drive_map(void *ptr,int x,int y,int size,const float *lines,unsigned count,unsigned ordinary,float ramp_x,float ramp_y){
 struct gpu_scene *s=ptr;
 if(!s||size<1||ordinary>count||(count&&!lines)||scene_target(s,s->canvas))return -1;
 SDL_Renderer *r=s->device;
 SDL_Rect box={x,y,size,size};
 SDL_SetRenderDrawColor(r,29,40,44,255);
 if(SDL_RenderFillRect(r,&box))return -1;
 for(unsigned i=0;i<count;i++){
  double ax=lines[4*i],ay=lines[4*i+1],bx=lines[4*i+2],by=lines[4*i+3];
  if(!scene_clip(&ax,&ay,&bx,&by,size-1,size-1))continue;
  if(i<ordinary)SDL_SetRenderDrawColor(r,155,168,167,255);
  else SDL_SetRenderDrawColor(r,255,193,85,255);
  SDL_RenderDrawLineF(r,x+ax,y+ay,x+bx,y+by);
 }
 SDL_SetRenderDrawColor(r,255,193,85,255);
 SDL_Rect ramp={x+(int)ramp_x-2,y+(int)ramp_y-2,5,5};
 SDL_RenderFillRect(r,&ramp);
 SDL_SetRenderDrawColor(r,146,173,175,255);
 SDL_RenderDrawRect(r,&box);
 SDL_SetRenderDrawColor(r,108,247,242,255);
 for(int row=0;row<9;row++)
  SDL_RenderDrawLine(r,x+size/2-row/2,y+size/2-5+row,x+size/2+row/2,y+size/2-5+row);
 return 0;
}

/* Botanical line drawings in the margin of a plant discovery page. */
int pocket_scene_plant_sketch(void *ptr,int x,int y,int w,int h,int kind){
 struct gpu_scene *s=ptr;
 if(!s||w<1||h<1||scene_target(s,s->canvas))return -1;
 float size=fminf(w,h)*.88f,cx=x+w*.5f,base=y+(h+size)*.5f;
 SDL_Renderer *r=s->device;
 SDL_SetRenderDrawBlendMode(r,SDL_BLENDMODE_BLEND);
 for(int stem=0;stem<(kind==2?1:3);stem++){
  float tilt=(stem-1)*.29f;
  if(kind==2)tilt=0;
  float len=size*(1.f-fabsf(tilt));
  float tip=cx+len*tilt;
  SDL_SetRenderDrawColor(r,58,75,48,230);
  SDL_RenderDrawLineF(r,cx,base,tip,base-len);
  int pairs=kind==2?14:kind==3?17:7;
  for(int j=1;j<pairs;j++){
   float t=(float)j/pairs;
   float ax=cx+len*tilt*t,ay=base-len*t;
   float span=len*(kind==2?.31f*(1.f-t):.19f*sinf(3.14159f*t));
   for(int sign=-1;sign<=1;sign+=2){
    float bx=ax+sign*span,by=ay+span*(kind==2?.37f:-.64f);
    SDL_SetRenderDrawColor(r,57,84,55,225);
    SDL_RenderDrawLineF(r,ax,ay,bx,by);
    if(kind==1){
     for(int k=1;k<=12;k++){
      float u=(k-.5f)/12.f;
      float mid=ay+(by-ay)*u,leaf=span*.22f*sinf(3.14159f*u);
      SDL_RenderDrawLineF(r,ax+(bx-ax)*u,mid-leaf,ax+(bx-ax)*u,mid+leaf);
     }
     if(j%2==0){
      SDL_SetRenderDrawColor(r,54,67,108,245);
      float radius=fmaxf(2.f,len*.025f);
      for(int k=-(int)radius;k<=(int)radius;k++){
       float half=sqrtf(radius*radius-k*k);
       SDL_RenderDrawLineF(r,ax+sign*span*.4f-half,ay+k,ax+sign*span*.4f+half,ay+k);
      }
     }
    }else{
     for(int k=1;k<9;k++){
      float u=k/9.f,px=ax+(bx-ax)*u,py=ay+(by-ay)*u;
      float needle=span*.20f*(1.f-u*.65f);
      SDL_RenderDrawLineF(r,px,py,px+sign*needle,py-needle);
      SDL_RenderDrawLineF(r,px,py,px+sign*needle,py+needle*.48f);
     }
    }
   }
  }
 }
 return 0;
}

/* First-person rod, bowed fly line and floating fly in the walk viewport. */
int pocket_scene_fishing_rod(void *ptr,int x,int y,int w,int h,float u,float v,float bend){
 struct gpu_scene *s=ptr;
 if(!s||scene_target(s,s->canvas))return -1;
 SDL_Renderer *r=s->device;
 SDL_Rect old,clip={x,y,w,h};
 SDL_bool clipped=SDL_RenderIsClipEnabled(r);
 SDL_RenderGetClipRect(r,&old);
 SDL_RenderSetClipRect(r,&clip);
 float bx=x+w*.60f,by=y+h,tx=x+w*.54f,ty=y+h*(.42f+.12f*bend);
 float ax=bx,ay=by;
 for(int i=1;i<=18;i++){
  float t=i/18.f,px=bx+(tx-bx)*t+.08f*w*sinf(t*3.14159f),py=by+(ty-by)*t;
  SDL_SetRenderDrawColor(r,i<5?195:95,i<5?148:84,i<5?86:66,255);
  for(int j=0;j<1+(int)(4*(1-t));j++)SDL_RenderDrawLineF(r,ax+j,ay,px+j,py);
  ax=px;ay=py;
 }
 /* The reel sits just above the cork grip. */
 float rx=bx+.010f*w,ry=by-.07f*h,radius=fminf(w,h)*.015f;
 SDL_SetRenderDrawColor(r,179,163,121,255);
 for(int i=0;i<14;i++){
  float a=i*.448799f,b=a+.448799f;
  SDL_RenderDrawLineF(r,rx+radius*cosf(a),ry+radius*sinf(a),rx+radius*cosf(b),ry+radius*sinf(b));
  if(i%3==0)SDL_RenderDrawLineF(r,rx,ry,rx+radius*cosf(a),ry+radius*sinf(a));
 }
 for(int i=1;i<=18;i++){
  float t=i/18.f,px=tx+(x+w*u-tx)*t,py=ty+(y+h*v-ty)*t+.064f*h*(1-bend)*sinf(t*3.14159f);
  SDL_SetRenderDrawColor(r,223,225,193,225);
  SDL_RenderDrawLineF(r,ax,ay,px,py);ax=px;ay=py;
 }
 SDL_SetRenderDrawColor(r,255,210,94,255);
 SDL_FRect fly={ax-3,ay-2,6,4};SDL_RenderFillRectF(r,&fly);
 SDL_RenderSetClipRect(r,clipped?&old:NULL);
 return 0;
}
