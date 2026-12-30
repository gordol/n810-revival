#include "walker_lod.h"

/* Baked skinning poses share indices, smooth normals and one material atlas. */
/* Each choice has its own hash stream. The carried-item bit is stripped by
 * the caller, so buying flowers cannot change a shopper's appearance. */
static unsigned market_choice(unsigned seed,unsigned channel,unsigned count){
 uint32_t x=seed+0x9e3779b9u*channel;
 x^=x>>16;x*=0x7feb352du;x^=x>>15;x*=0x846ca68bu;x^=x>>16;
 return x%count;
}

enum { MARKET_HEAD_LOOKS=9 };
static const float market_dyes[][3]={
 {.12,.14,.17},{.26,.28,.30},{.48,.48,.46},{.84,.80,.71},{.95,.91,.86},
 {.14,.21,.32},{.24,.36,.51},{.41,.59,.69},{.12,.41,.42},{.27,.43,.34},
 {.37,.39,.22},{.61,.53,.37},{.46,.31,.22},{.70,.36,.22},{.75,.56,.22},
 {.57,.20,.21},{.41,.17,.25},{.50,.34,.49},{.72,.47,.53},{.48,.48,.65}
};
static const float market_hair_colors[][3]={
 {.09,.075,.069},{.19,.12,.08},{.35,.22,.15},{.51,.26,.14},
 {.59,.46,.29},{.78,.67,.48},{.48,.46,.43},{.78,.77,.72}
};
/* Art-directed frequencies for the simulated crowd. All eight swatches
 * remain reachable at every complexion, including silver hair. */
static const float *market_hair_swatch(unsigned seed){
 unsigned tone=market_choice(seed,7,16),roll=market_choice(seed,9,100);
 if(roll<9)return market_hair_colors[6+roll%2];
 if(roll<9+(16-tone))return market_hair_colors[5];
 if(roll<32-tone)return market_hair_colors[4];
 if(roll<39-tone)return market_hair_colors[3];
 return market_hair_colors[market_choice(seed,13,3)];
}
void pocket_scene_casualty(void *ptr,unsigned slot,const float *joints){
 struct gpu_scene *s=ptr;
 if(s && joints && slot<96)memcpy(s->casualty[slot],joints,sizeof(s->casualty[slot]));
}
void pocket_scene_avatar_motion(void *ptr,float weight,float run,float stride,float look,float right,float left,float pitch){
 struct gpu_scene *s=ptr;
 if(s)memcpy(s->avatar_motion,(float[]){weight,run,stride,look,right,left,pitch},sizeof(s->avatar_motion));
}
static void market_person_release(struct posed_person *model){
 glDeleteBuffers(1,&model->mesh);glDeleteTextures(1,&model->atlas);glDeleteProgram(model->program);
 glDeleteBuffers(1,&model->walk_mesh);
 model->walk_mesh=model->mesh=model->atlas=model->program=0;
}

int pocket_scene_market_person(void *ptr,unsigned slot,const void *data,unsigned bytes){
 struct gpu_scene *s=ptr;
 uint32_t header[6];
 if(!s||slot>=2||!data||bytes<sizeof(header))return SDL_SetError("Incomplete market person");
 struct posed_person *model=&s->people[slot];
 memcpy(header,data,sizeof(header));
 unsigned nv=header[1],ni=header[2],frames=header[3],w=header[4],h=header[5];
 if(memcmp(data,"NPC3",4)||!nv||nv>100000||!ni||ni>500000||(frames!=28 && frames!=29 && frames!=37)||w!=2048||h!=2048)
  return SDL_SetError("Invalid market person");
 size_t geometry=4u*ni+12u*nv*(1u+frames);
 size_t contacts=frames*sizeof(model->sole[0]);
 if(sizeof(header)+contacts+geometry+4u*w*h!=bytes)return SDL_SetError("Invalid market mesh length");
 model->frames=frames;
 memcpy(model->sole,(const unsigned char *)data+sizeof(header),contacts);
 const unsigned char *mesh=(const unsigned char *)data+sizeof(header)+contacts;
 /* Stable grip and crown vertices in the two packaged NPC3 topologies. */
 static const unsigned anchor_vertex[2][2]={{4673,3934},{4257,3160}};
 const int16_t *posed=(const int16_t *)(mesh+4u*ni+12u*nv);
 for(unsigned j=0;j<2;j++){
  unsigned v=anchor_vertex[slot][j];
  if(v>=nv)return SDL_SetError("Missing market person attachment");
  for(unsigned f=0;f<frames;f++)for(unsigned k=0;k<3;k++)
   model->attachments[f][j][k]=posed[6u*(f*nv+v)+k]*.0001f;
 }
 model->skin_tile=slot==0?6u:5u;
 const uint32_t *indices=(const uint32_t *)mesh;
 for(unsigned i=0;i<ni;i++)if(indices[i]>=nv)return SDL_SetError("Invalid person index");
 if(scene_target(s,s->canvas)||SDL_RenderFlush(s->device))return -1;
 if(model->program)return 0;
 const char *vs="#version 120\n"
  "uniform float blend,face,skinTile;uniform int outfit,pantCut;uniform vec4 shape;varying vec3 body,uv;varying float light;"
  "uniform vec3 gripLeft,gripRight,restHand;uniform float workLean;"
  "uniform vec3 task;uniform int seated,player;uniform vec4 motion;uniform vec2 toes;uniform float nod;uniform vec3 ankle[2];"
  "uniform int fallen;uniform vec2 joints[11];"
  "vec2 bone(vec2 p,int a,int b,float h,float f,float endH,float endF){"
  "vec2 rest=normalize(vec2(endH-h,endF-f)),dir=normalize(joints[b]-joints[a]+vec2(.00001,0));"
  "vec2 d=p-vec2(h,f);float c=dot(rest,dir),s=rest.x*dir.y-rest.y*dir.x;"
  "return joints[a]+vec2(c*d.x-s*d.y,s*d.x+c*d.y);}"
  // Rotate a rest-space limb around a joint without flattening its cross section.
  "vec3 followJoint(vec3 offset,vec3 src,vec3 dst){"
  "vec3 a=normalize(src),b=normalize(dst),axis=cross(a,b);"
  "vec3 v=cross(axis,offset);"
  "return offset+v+cross(axis,v)/max(.01,1.+dot(a,b));}"
  "vec2 swivel(vec2 p,float a){return vec2(cos(a)*p.x+sin(a)*p.y,cos(a)*p.y-sin(a)*p.x);}"
  "void main(){vec3 pos=mix(gl_Vertex.xyz,gl_MultiTexCoord1.xyz,blend)*.0001;"
  "pos.x*=1.+face*smoothstep(1.37,1.54,pos.y);"
  "vec3 n=normalize(mix(gl_Normal,gl_MultiTexCoord2.xyz/32767.,blend));"
  "body=gl_MultiTexCoord3.xyz*.0001;"
  "if(player!=0){vec3 run=mix(gl_MultiTexCoord4.xyz,gl_MultiTexCoord5.xyz,blend)*.0001;"
  "pos=mix(body,mix(pos,run,motion.y),motion.x);"
  "int leg=body.x>0.?1:0;float side=leg==1?1.:-1.;"
  "float lower=(1.-smoothstep(.70,.97,body.y))*(1.-smoothstep(.14,.22,abs(body.x))*smoothstep(.58,.75,body.y));"
  "float reach=(pos.z-body.z);float a=motion.z;"
  "pos.x+=lower*(.70*sin(a)*reach+side*.085*abs(sin(a))*motion.x);"
  "pos.z+=lower*(cos(a)-1.)*reach;"
  "float foot=1.-smoothstep(.10,.43,body.y);float toe=leg==1?toes.y:toes.x;"
  "vec2 offset=pos.xz-ankle[leg].xz;pos.xz+=swivel(offset,toe*foot)-offset;"
  "float neck=smoothstep(1.36,1.54,body.y);float twist=motion.w*neck;"
  "pos.yz=vec2(1.44,0.)+swivel(pos.yz-vec2(1.44,0.),-nod*neck);n.yz=swivel(n.yz,-nod*neck);"
  "pos.xz=swivel(pos.xz,twist);n.xz=swivel(n.xz,twist+toe*foot);}"
  "if(seated!=0){float limb=1.-smoothstep(.76,.90,body.y);"
  "float knee=1.-smoothstep(.02,.47,abs(body.y-.46));"
  "float arm=smoothstep(.14,.22,abs(body.x))*smoothstep(.58,.76,body.y)*(1.-smoothstep(.85,1.38,body.y));"
  "pos.z+=.40*knee*limb+.45*arm+.13*smoothstep(.86,1.45,body.y);"
  "pos.y+=.31*limb+.32*arm;pos.x+=sign(body.x)*.12*limb;}"
  // Measure on the same standing key for every pose, then apply the offset
  // to both skin and clothes. Keep shoes planted and the face undistorted.
  "float y=body.y*(skinTile==5.?1.06:1.),x=body.x+.018;"
  "float core=1.-smoothstep(.16,.235,abs(x));"
  "float belly=exp(-38.*(y-1.05)*(y-1.05)),hips=exp(-35.*(y-.89)*(y-.89));"
  "float bust=exp(-76.*(y-1.32)*(y-1.32));"
  "float trunk=smoothstep(.22,.77,y)*(1.-smoothstep(1.39,1.53,y));"
  "float thigh=exp(-24.*(y-.62)*(y-.62));"
  "float reach=clamp(x/.15,-1.,1.);"
  "vec3 unshaped=pos;"
  "pos.x+=reach*(.080*shape.x*trunk+.045*shape.y*hips+.034*shape.w*belly);"
  "pos.x+=clamp(x-sign(x)*.100,-.075,.075)*.38*shape.x*thigh;"
  "float front=smoothstep(-.025,.075,body.z);"
  "pos.z+=core*(front*(.065*shape.x*belly+.035*shape.w*belly+(.032*shape.z+.018*shape.x)*bust)"
  "-(1.-front)*hips*(.028*shape.y+.028*shape.x));"
  "pos.z+=(body.z-.02)*.30*shape.x*thigh;"
  "float hand=smoothstep(.145,.18,abs(x))*(1.-smoothstep(.84,.99,y))*smoothstep(.60,.70,y);"
  "pos=mix(pos,unshaped+vec3(sign(x)*.080*shape.x,0.,0.),hand);"
  // Rotate around the upper arm and bend the elbow, using rest-space
  // weights so the wrist and cuff move together. Feet remain planted.
  "if(task.x>0.){float side=step(0.,body.x);float f=mix(task.x,task.y,side);"
  "float sleeve=smoothstep(.14,.205,abs(body.x))*(1.-smoothstep(1.32,1.445,body.y));"
  "if(gl_MultiTexCoord0.z<.5 && body.y>.58 && body.y<1.06)sleeve=1.;else sleeve*=smoothstep(.61,.75,body.y);"
  "if(gl_MultiTexCoord0.z>1.5)sleeve=0.;"
  // Keep both hands on the carton throughout the walk cycle.
  "if(task.z>1.5){"
  "float coreBend=smoothstep(.77,1.44,body.y);"
  "pos.z+=workLean*coreBend;pos.y-=.53*workLean*coreBend;"
  "if(sleeve>0.){"
  // The avatar origin sits slightly to the right of the torso. Mirror the
  // baked palm around the spine. Solve the elbow in a down/outward plane.
  "float signX=2.*side-1.;"
  "vec3 grip=mix(gripLeft,gripRight,side);"
  "vec3 palm=vec3(mix(restHand.x,-restHand.x-.046,side),restHand.y+.034,restHand.z-.029);"
  "vec3 joint=vec3(palm.x+.017*signX,1.064,.055);"
  "vec3 root=vec3(palm.x-.029*signX,skinTile==5.?1.29:1.355,.025);"
  "vec3 shoulder=root+vec3(0.,-.53,1.)*workLean;"
  "vec3 axis=normalize(grip-shoulder),pole=vec3(.64*signX,-1.,-.38);"
  "vec3 bend=normalize(pole-axis*dot(axis,pole));"
  "float radius=.5*(length(root-joint)+length(joint-palm));"
  "float halfSpan=.5*distance(shoulder,grip);"
  "vec3 elbow=.5*(shoulder+grip)+bend*sqrt(max(.0004,radius*radius-halfSpan*halfSpan));"
  "float upper=smoothstep(1.01,1.115,body.y);"
  "vec3 arm=shoulder+followJoint(body-root,joint-root,elbow-shoulder);"
  "vec3 fore=grip+followJoint(body-palm,joint-palm,elbow-grip);"
  "n=normalize(mix(n,mix(followJoint(n,joint-palm,elbow-grip),"
  "followJoint(n,joint-root,elbow-shoulder),upper),sleeve));"
  "pos=mix(pos,mix(fore,arm,upper),sleeve);}"
  "}else{"
  "pos=mix(pos,body,sleeve*task.z);"
  "vec2 arm=pos.yz-vec2(1.12,0.);"
  "pos.yz+=sleeve*(1.-smoothstep(1.065,1.18,body.y))*(swivel(arm,.90*f)-arm);"
  "arm=pos.yz-vec2(1.37,0.);pos.yz+=sleeve*(swivel(arm,.52*f)-arm);"
  "pos.z+=.062*task.x*smoothstep(.85,1.52,body.y);}}"
  "if(gl_MultiTexCoord0.z>1.5&&gl_MultiTexCoord0.z<2.5){float leg=1.-smoothstep(.49,.78,body.y);"
  "if(pantCut==2||pantCut==4)pos+=n*(.010*leg*smoothstep(.10,.19,body.y));}"
  "if(gl_MultiTexCoord0.z>.5&&gl_MultiTexCoord0.z<1.5){"
  // Maya's hem is tucked inside the trousers. Fade extra cloth thickness
  // above the waistband in rest coordinates so it stays tucked in every pose.
  "vec3 cloth=skinTile==5.?n*smoothstep(.98,1.065,body.y):n;"
  "if(outfit==3||outfit==6||outfit==12)pos+=cloth*.013;"
  "if(outfit==8||outfit==9)pos+=cloth*(outfit==8?.012:.018);"
  "if(outfit==10)pos+=cloth*(.021+.008*cos(body.y*78.));"
  "if(outfit==4)pos+=cloth*.024*(1.-smoothstep(.15,.22,abs(body.x)));}"
  "float tile=floor(gl_MultiTexCoord0.x*4.)+4.*floor(gl_MultiTexCoord0.y*4.);"
  "if(((outfit>=8 && outfit<=10)||outfit==12) && tile==skinTile && body.y>.82 && body.y<1.40 && abs(body.x)>.105)pos+=n*.009;"
  "light=.89+.62*max(0.,dot(normalize(gl_NormalMatrix*n),normalize(gl_LightSource[0].position.xyz)))+.14*n.y;"
  "if(fallen!=0){vec2 p=pos.yz;int k=body.x>0.?5:3;int e=body.x>0.?9:7;"
  "vec2 leg=mix(bone(p,k,k+1,.47,.02,.09,0.),bone(p,0,k,.90,0.,.47,.02),smoothstep(.41,.53,body.y));"
  "vec2 arm=mix(bone(p,e,e+1,1.13,0.,.85,.025),bone(p,1,e,1.41,0.,1.13,0.),smoothstep(1.06,1.18,body.y));"
  "vec2 core=mix(bone(p,0,1,.9,0.,1.41,0.),bone(p,1,2,1.41,0.,1.65,0.),smoothstep(1.38,1.47,body.y));"
  "pos.yz=mix(mix(leg,core,smoothstep(.80,.94,body.y)),arm,smoothstep(.15,.22,abs(body.x))*smoothstep(.62,.77,body.y)*(1.-smoothstep(1.35,1.46,body.y)));}"
  "uv=gl_MultiTexCoord0.xyz;gl_Position=gl_ModelViewProjectionMatrix*vec4(pos,1.);}";
 const char *fs="#version 120\n"
  "uniform vec3 coat,trousers,footwear,hairColor;uniform float complexion,skinTile;uniform int worker,outfit,hair,pantCut,shoeCut,glasses,necklace,wristwatch;uniform sampler2D atlas;varying vec3 body,uv;varying float light;"
  "void main(){if(uv.z>3.5){if(abs(uv.z-float(glasses))>.25)discard;"
  "gl_FragColor=vec4((glasses==4?vec3(.14,.08,.05):vec3(.16,.18,.20))*(light*light)+.065*light,1.);return;}"
  "vec4 c=texture2D(atlas,uv.xy);if(c.a<.46)discard;"
  "vec3 paint=c.rgb;if(uv.z>.5 && uv.z<2.5)paint*=uv.z<1.5?coat:trousers;"
  "if(uv.z>.5 && uv.z<1.5 && (outfit==1||outfit==2)){vec2 p=fract(uv.xy*4.);float line=smoothstep(.76,.95,cos(96.*p.y));"
  "if(outfit==2)line=max(line,smoothstep(.79,.95,cos(80.*p.x)));paint=mix(paint,vec3(.78,.74,.60)*c.r,.40*line);}"
  "if(outfit==3 && uv.z>.5 && uv.z<1.5){float yoke=smoothstep(1.26,1.27,body.y);paint*=mix(1.,.56,yoke);"
  "float zip=(1.-smoothstep(.002,.006+fwidth(body.x),abs(body.x)))*smoothstep(.045,.08,body.z);"
  "paint=mix(paint,vec3(.68,.64,.52),zip*.85);}"
  "if(uv.z>.5 && uv.z<1.5 && outfit>=4){float arm=smoothstep(.14,.21,abs(body.x));"
  "if(outfit==4){float quilt=.82+.18*smoothstep(.10,.35,abs(fract(body.y*12.)-.5));"
  "paint=mix(paint*quilt,vec3(.78,.74,.65)*c.r,arm);}"
  "if(outfit==5)paint=mix(paint,c.r*vec3(.92,.83,.63),smoothstep(1.06,1.08,body.y)*(1.-smoothstep(1.16,1.18,body.y)));"
  "if(outfit==6){float bib=smoothstep(1.20,1.23,body.y);paint=mix(paint,c.r*vec3(.13,.18,.23),bib*.8);}"
  "if(outfit==7)paint=mix(paint,c.r*vec3(.19,.27,.31),arm*smoothstep(1.0,1.18,body.y));}"
  // Frame-independent cloth coordinates keep seams attached throughout the gait.
  "if(outfit>=8 && uv.z>.5 && uv.z<1.5){float front=smoothstep(.015,.065,body.z);"
  "float x=abs(body.x),y=body.y;float seam=fwidth(body.x)+.002;"
  "if(outfit==8){float opening=.032+.45*max(y-1.14,0.);float neck=front*(1.-smoothstep(opening-seam,opening+seam,x));"
  "paint=mix(paint,c.rgb*vec3(.95,.86,.70),neck);paint*=1.-front*.24*(1.-smoothstep(.004,.012,abs(x-opening)));}"
  "if(outfit==9){float phase=body.x*320.+1.8*sin(y*74.);float rib=cos(phase)*(1.-smoothstep(.5,2.8,fwidth(phase)));"
  "paint*=.96+.14*rib;paint=mix(paint,c.r*vec3(.78,.72,.60),.78*smoothstep(1.26,1.28,y));}"
  "if(outfit==10){float wave=.5+.5*cos(78.*y+2.5*x);paint*=.74+.31*wave;"
  "paint=mix(paint,vec3(.70,.66,.61),front*(1.-smoothstep(.002,.005+seam,x)));}"
  "if(outfit==11){float bib=(1.-smoothstep(.116,.127,x))*(1.-smoothstep(1.25,1.27,y));"
  "float straps=1.-smoothstep(.013,.022,abs(x-.091));paint=mix(paint,c.r*vec3(.27,.39,.48),max(bib,straps));}"
  "if(outfit==12){float zipper=front*(1.-smoothstep(.004,.006+seam,x));"
  "float tape=1.-smoothstep(.006,.009+seam,abs(y-1.24-.28*x));"
  "paint=mix(coat*(.82+.14*smoothstep(1.24,1.27,y-.28*x)),vec3(.69,.72,.70),.72*tape);"
  "paint=mix(paint,vec3(.09,.12,.13),zipper);}}"
  "if(uv.z>1.5 && uv.z<2.5){float y=body.y,x=abs(body.x);"
  "if(pantCut==1)paint=mix(paint,vec3(.66,.66,.63)*c.r,.32*exp(-52.*(y-.49)*(y-.49)));"
  "if(pantCut==2){float pocket=smoothstep(.15,.17,x)*smoothstep(.52,.53,y)*(1.-smoothstep(.69,.70,y));paint*=1.-.32*pocket;}"
  "if(pantCut==3)paint=mix(paint,.68*c.rgb,.76*smoothstep(.17,.187,x));"
  "if(pantCut==4)paint*=.61+.39*smoothstep(.195,.205,y);"
  "if(pantCut==5)paint+=vec3(.13)*exp(-180.*abs(x-.10))*smoothstep(.04,.09,body.z);}"
  "if(worker==0 && uv.z>2.5 && uv.z<3.5){float y=body.y,z=body.z;"
  "float height=skinTile==5.? .19:.09;float h=y/height;"
  "paint=footwear*(.75+.25*smoothstep(0.,1.,h));"
  "if(shoeCut==1)paint=mix(paint,vec3(.84,.82,.75),1.-smoothstep(.14,.22,h));"
  "if(shoeCut==2)paint*=.62+.38*smoothstep(.04,.065,z);"
  "if(shoeCut==3)paint=mix(paint,vec3(.74,.70,.61),.76*(1.-smoothstep(.004,.012,abs(z-.074))));"
  "if(shoeCut==4)paint=mix(paint,.5*footwear+.15,.83*smoothstep(.44,.50,h));"
  "if(shoeCut==5)paint=mix(paint,vec3(.75,.72,.66),.62*smoothstep(.48,.60,h)*smoothstep(.4,.9,cos(190.*z)));}"
  "float tile=floor(uv.x*4.)+4.*floor(uv.y*4.);if(tile==skinTile){"
  "vec3 reference=skinTile==5.?vec3(.80,.62,.49):vec3(.85,.69,.57);"
  "vec3 target=mix(vec3(.98,.81,.71),vec3(.72,.48,.34),min(1.,2.*complexion));"
  "target=mix(target,vec3(.32,.19,.14),max(0.,2.*complexion-1.));"
  "paint=c.rgb*(target/reference);}"
  // Maya's base top leaves her arms bare. Extend the outer garment onto the
  // animated arm surface down to the wrist, keeping hands, face and neck free.
  "if(tile==skinTile && ((outfit>=8 && outfit<=10)||outfit==12) && abs(body.x)>.105 && body.y>.82 && body.y<1.40){"
  "float cuff=smoothstep(.82,.835,body.y);vec3 sleeve=coat*(.78+.15*smoothstep(.855,.871,body.y));"
  "if(outfit==10)sleeve*=.82+.18*cos(78.*body.y);if(outfit==9)sleeve=mix(sleeve,vec3(.78,.72,.60),.78*smoothstep(1.26,1.28,body.y));"
  "paint=mix(paint,sleeve,cuff);}"
  "if(wristwatch!=0 && (tile==skinTile||uv.z==1.) && body.x<-.16){"
  "float y=body.y*(skinTile==5.?1.06:1.);float band=1.-smoothstep(.010,.015,abs(y-.855));"
  "vec3 watch=mix(vec3(.18,.12,.08),vec3(.68,.70,.68),smoothstep(.16,.18,body.z));paint=mix(paint,watch,band);}"
  "if(tile==skinTile+2. && hair>=1)discard;if(tile==skinTile+2.)paint=hairColor*(.64+1.5*dot(c.rgb,vec3(.30,.59,.11)));"
  "if(worker!=0 && uv.z>2.5 && uv.z<3.5)paint=mix(vec3(.075,.08,.07),vec3(.25,.25,.22),c.g);"
  "if(necklace>0 && (tile==skinTile || (uv.z>.5 && uv.z<1.5)) && body.z>.052){"
  "float x=body.x+.028,y=body.y*(skinTile==5.?1.06:1.);"
  "float chain=abs(y-(1.385+5.2*x*x));float aa=max(.0007,fwidth(chain));"
  "float metal=(1.-smoothstep(.0015,.0015+aa,chain))*(1.-smoothstep(.071,.076,abs(x)));"
  "if(necklace==2)metal=max(metal,1.-smoothstep(.009,.012,length(vec2(x,(y-1.376)*.74))));"
  "paint=mix(paint,necklace==2?vec3(.87,.66,.28):vec3(.78,.80,.82),metal);}"
  // Scrubs, security, shop apron, kitchen whites and reflective workwear.
  "bool uniformSleeve=tile==skinTile && abs(body.x)>.105 && body.y>.96 && body.y<1.435;"
  "if(worker>=2 && ((uv.z>.5 && uv.z<2.5)||uniformSleeve)){float y=body.y*(skinTile==5.?1.06:1.),x=abs(body.x);"
  "bool shirt=uniformSleeve || uv.z<1.5;vec3 dye=shirt?vec3(.06,.48,.51):vec3(.045,.26,.31);"
  "if(worker==3)dye=shirt?vec3(.12,.22,.35):vec3(.06,.09,.16);"
  "if(worker==4 || worker==5){dye=shirt?vec3(.92,.89,.78):vec3(.10,.13,.16);"
  "if(body.z>0. && x<.165 && y<1.31 && (y<1.09 || x<.12))dye=worker==4?vec3(.04,.35,.21):vec3(.17,.19,.22);}"
  "if(worker==6){dye=shirt && x<.18?vec3(.99,.47,.045):vec3(.1,.15,.21);"
  "if(shirt && x<.18 && (abs(y-1.08)<.032 || (y>1.08 && abs(x-.097)<.023)))dye=vec3(.94,.98,.69);}"
  "if(shirt && body.z>.04 && abs(body.x-.081)<.042 && abs(y-1.255)<.029)dye=y>1.265?vec3(.14,.24,.35):vec3(.98,.96,.88);"
  "if(shirt && worker==2 && y>1.31 && abs(y-1.32-x)<.011)dye*=.42;"
  "paint=dye*(.42+.71*c.r);}"
  "if(uv.z>.5 && uv.z<2.5){vec2 weave=fract(uv.xy*4.)*vec2(230.,360.);"
  "vec2 fade=1.-smoothstep(vec2(.12),vec2(.50),fwidth(uv.xy)*4.*vec2(230.,360.));"
  "paint*=1.+.040*fade.x*cos(6.283*weave.x)+.035*fade.y*cos(6.283*weave.y);}"
  "gl_FragColor=vec4(paint*light*gl_LightSource[0].ambient.rgb,1.);}";

 GLuint vert=wildlife_shader(GL_VERTEX_SHADER,vs);if(!vert)return -1;
 GLuint frag=wildlife_shader(GL_FRAGMENT_SHADER,fs);if(!frag){glDeleteShader(vert);return -1;}
 model->program=glCreateProgram();
 glAttachShader(model->program,vert);glAttachShader(model->program,frag);glLinkProgram(model->program);
 glDeleteShader(vert);glDeleteShader(frag);
 GLint ok;glGetProgramiv(model->program,GL_LINK_STATUS,&ok);
 if(!ok){market_person_release(model);return SDL_SetError("Market person shader failed to link");}
 GLint previous,allocated;
 glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&previous);
 glPushAttrib(GL_TEXTURE_BIT);glPushClientAttrib(GL_CLIENT_PIXEL_STORE_BIT);
 glGenBuffers(1,&model->mesh);glBindBuffer(GL_ARRAY_BUFFER,model->mesh);
 glBufferData(GL_ARRAY_BUFFER,geometry,mesh,GL_STATIC_DRAW);
 glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&allocated);
 glBindBuffer(GL_ARRAY_BUFFER,previous);
 glActiveTexture(GL_TEXTURE0);glGenTextures(1,&model->atlas);glBindTexture(GL_TEXTURE_2D,model->atlas);
 glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);glPixelStorei(GL_UNPACK_ALIGNMENT,1);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
 glPixelStorei(GL_UNPACK_SKIP_ROWS,0);glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);
 glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,w,h,0,GL_RGBA,GL_UNSIGNED_BYTE,mesh+geometry);
 glGenerateMipmap(GL_TEXTURE_2D);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR_MIPMAP_LINEAR);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
 GLint tex_w;glGetTexLevelParameteriv(GL_TEXTURE_2D,0,GL_TEXTURE_WIDTH,&tex_w);
 glPopClientAttrib();glPopAttrib();
 if((size_t)allocated!=geometry||tex_w!=(GLint)w){market_person_release(model);return SDL_SetError("Market person upload failed");}
 model->nv=nv;model->ni=ni;
 const float *uv=(const float *)(indices+ni);
 uint32_t *lod=malloc(2*ni*sizeof(*lod));
 if(lod){
  unsigned mid=walker_indices(lod,indices,ni,uv,posed,nv,300);
  unsigned far_count=walker_indices(lod+mid,indices,ni,uv,posed,nv,700);
  if(mid && far_count){
   glGenBuffers(1,&model->walk_mesh);
   glBindBuffer(GL_ARRAY_BUFFER,model->walk_mesh);
   glBufferData(GL_ARRAY_BUFFER,(mid+far_count)*sizeof(*lod),lod,GL_STATIC_DRAW);
   glGetBufferParameteriv(GL_ARRAY_BUFFER,GL_BUFFER_SIZE,&allocated);
   glBindBuffer(GL_ARRAY_BUFFER,previous);
   if((size_t)allocated==(mid+far_count)*sizeof(*lod)){
    model->walk_count[0]=mid;model->walk_count[1]=far_count;
   }else{glDeleteBuffers(1,&model->walk_mesh);model->walk_mesh=0;}
  }
  free(lod);
 }
 return 0;
}

/* One transform drives the grip targets and the tool. Angles are measured
 * around the worker's lateral axis. Positive pitch drives the head down. */
struct workstroke { float y,z,pitch,lean; };
static struct workstroke field_stroke(int job,float clock,float pose){
 float lift=.5f+.5f*cosf(clock*(job==14?7.f:4.8f));
 float swing=lift*lift*(3.f-2.f*lift);
 switch(job){
 case 17:{
  float t=pose*pose*(3.f-2.f*pose);
  return (struct workstroke){1.03f-.257f*t,.364f+.30f*t,0,.03f+.27f*t};
 }
 case 10:return (struct workstroke){1.03f+.018f*sinf(pose*1.0472f),.364f,0,.03f};
 case 11:return (struct workstroke){.93f+.47f*swing,.47f,-1.21f*swing+.4f,.17f*(1.f-swing)};
 case 12:return (struct workstroke){.73f+.38f*lift,.45f,.78f-.38f*lift,.32f*(1.f-lift)};
 case 13:return (struct workstroke){.96f,.39f+.16f*sinf(clock*7.f),.27f,.16f+.07f*sinf(clock*7.f)};
 case 16:return (struct workstroke){.94f,.445f,.15f+.65f*lift,.125f};
 case 14:return (struct workstroke){1.02f+.23f*swing,.44f,.36f-1.32f*swing,.11f*(1.f-swing)};
 default:return (struct workstroke){.71f+.1f*lift,.37f,0,.31f};
 }
}

static void market_person_render(struct posed_person *model,int kind,float pose,const float *coat,float face,unsigned identity,float anchors[2][3],const float *motion,const float *rig,int shell,unsigned lod,int duty,float clock){
 if(!model->program)return;
 float progress=pose;
 if(duty==17)pose=12.f;
 /* Strides wrap. The standing keys share planted feet. A throw or
    catch starts from its own resting stance; pose 18 settles from a stride. */
 unsigned a,b;
 float weight;
 int seated=pose>=40.f && pose<60.f;
 if(pose>=60.f && pose<72.f){
  float cycle=pose-60.f;
  a=16+(unsigned)cycle;b=16+((unsigned)cycle+1)%12;weight=cycle-floorf(cycle);
 }else if(pose>=41.f && model->frames==37){
  float cycle=fmodf(pose-41.f,8.f);
  a=29+(unsigned)cycle;b=29+((unsigned)cycle+1)%8;weight=cycle-floorf(cycle);
 }else if(seated){a=b=model->frames>28?28:12;weight=0.f;}else if(pose>=20.f){
  float phase=fmodf(pose-20.f,12.f);a=16+(unsigned)phase;b=16+((unsigned)phase+1)%12;weight=phase-floorf(phase);
 }else if(pose<12.f){
  a=(unsigned)pose;b=(a+1)%12;weight=pose-a;
 }else if(pose<14.f){
  a=12;b=13;weight=pose-12.f;
 }else if(pose<16.f){
  a=12;b=14;weight=pose-14.f;
 }else if(pose<18.f){
  a=13;b=15;weight=pose-16.f;
 }else{
  a=0;b=12;weight=pose-18.f;
 }
 weight=fmaxf(0.f,fminf(1.f,weight));
 if(anchors)for(int j=0;j<2;j++)for(int k=0;k<3;k++){
  float u=model->attachments[a][j][k],v=model->attachments[b][j][k];anchors[j][k]=u+(v-u)*weight;
 }
 unsigned ra=16+a%12,rb=16+b%12;
 if(motion && anchors)for(int j=0;j<2;j++)for(int k=0;k<3;k++){
  float run=model->attachments[ra][j][k]*(1-weight)+model->attachments[rb][j][k]*weight;
  float rest=model->attachments[12][j][k];
  anchors[j][k]=rest+motion[0]*(anchors[j][k]+motion[1]*(run-anchors[j][k])-rest);
 }
 float ankles[2][3]={{0}};
 glPushAttrib(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT|GL_ENABLE_BIT|GL_CURRENT_BIT);
 glDisable(GL_TEXTURE_2D);glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);
 for(int side=0;side<2;side++){
  const float *from=model->sole[a][side],*to=model->sole[b][side];
  float x=from[0]+weight*(to[0]-from[0]),z=from[2]+weight*(to[2]-from[2]);
  float gap=from[1]+weight*(to[1]-from[1]),opacity=.52f*fmaxf(0.f,1.f-gap/.22f);
  if(motion){
   float point[3]={x,gap,z};
   const float *rest=model->sole[12][side];
   for(int k=0;k<3;k++){
    float run=model->sole[ra][side][k]*(1-weight)+model->sole[rb][side][k]*weight;
    point[k]=rest[k]+motion[0]*(point[k]+motion[1]*(run-point[k])-rest[k]);
   }
   int leg=rest[0]>0;
   float reach=point[2]-rest[2],lateral=sinf(motion[2]);
   x=point[0]+.70f*lateral*reach+(leg?1:-1)*.085f*fabsf(lateral)*motion[0];
   z=point[2]+(cosf(motion[2])-1)*reach;opacity=.52f*fmaxf(0.f,1.f-point[1]/.22f);
   ankles[leg][0]=x;ankles[leg][2]=z;
  }
  if(seated || rig)continue;
  glBegin(GL_TRIANGLE_FAN);glColor4f(.07f,.06f,.05f,opacity);glVertex3f(x,.006f,z);
  glColor4f(.08f,.07f,.06f,0.f);
  for(int j=0;j<=20;j++){float angle=j*.3141593f;
   glVertex3f(x+.105f*cosf(angle),.006f,z+.17f*sinf(angle));}
  glEnd();
 }
 glPopAttrib();
 size_t uv=model->ni*4u,first=uv+model->nv*12u,step=model->nv*12u;
 size_t pa=first+step*a,pb=first+step*b;
 GLint previous,index;
 glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&previous);glGetIntegerv(GL_ELEMENT_ARRAY_BUFFER_BINDING,&index);
 glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);glPushAttrib(GL_TEXTURE_BIT);
 glBindBuffer(GL_ARRAY_BUFFER,model->mesh);glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,model->mesh);
 glVertexPointer(3,GL_SHORT,12,(const void *)pa);glEnableClientState(GL_VERTEX_ARRAY);
 glNormalPointer(GL_SHORT,12,(const void *)(pa+6));glEnableClientState(GL_NORMAL_ARRAY);
 glDisableClientState(GL_COLOR_ARRAY);
 glClientActiveTexture(GL_TEXTURE0);glEnableClientState(GL_TEXTURE_COORD_ARRAY);glTexCoordPointer(3,GL_FLOAT,12,(const void *)uv);
 glClientActiveTexture(GL_TEXTURE1);glEnableClientState(GL_TEXTURE_COORD_ARRAY);glTexCoordPointer(3,GL_SHORT,12,(const void *)pb);
 glClientActiveTexture(GL_TEXTURE2);glEnableClientState(GL_TEXTURE_COORD_ARRAY);glTexCoordPointer(3,GL_SHORT,12,(const void *)(pb+6));
 glClientActiveTexture(GL_TEXTURE3);glEnableClientState(GL_TEXTURE_COORD_ARRAY);glTexCoordPointer(3,GL_SHORT,12,(const void *)(first+12*step));
 if(motion){
  glClientActiveTexture(GL_TEXTURE4);glEnableClientState(GL_TEXTURE_COORD_ARRAY);glTexCoordPointer(3,GL_SHORT,12,(const void *)(first+ra*step));
  glClientActiveTexture(GL_TEXTURE5);glEnableClientState(GL_TEXTURE_COORD_ARRAY);glTexCoordPointer(3,GL_SHORT,12,(const void *)(first+rb*step));
 }
 glActiveTexture(GL_TEXTURE0);glBindTexture(GL_TEXTURE_2D,model->atlas);
 glUseProgram(model->program);
 glUniform1i(glGetUniformLocation(model->program,"fallen"),rig!=NULL);
 if(rig)glUniform2fv(glGetUniformLocation(model->program,"joints[0]"),11,rig);
 glUniform1i(glGetUniformLocation(model->program,"seated"),seated && model->frames==28);
 glUniform1i(glGetUniformLocation(model->program,"player"),motion!=NULL);
 if(motion){
  glUniform4fv(glGetUniformLocation(model->program,"motion"),1,motion);
  glUniform2fv(glGetUniformLocation(model->program,"toes"),1,motion+4);
  glUniform1f(glGetUniformLocation(model->program,"nod"),motion[6]);
  glUniform3fv(glGetUniformLocation(model->program,"ankle[0]"),2,&ankles[0][0]);
 }
 glUniform1f(glGetUniformLocation(model->program,"blend"),weight);
 glUniform1i(glGetUniformLocation(model->program,"outfit"),shell?12:kind==1 || duty?0:market_choice(identity,1,12));
 glUniform1f(glGetUniformLocation(model->program,"complexion"),market_choice(identity,7,16)/15.f);
 glUniform1i(glGetUniformLocation(model->program,"hair"),shell?1:kind==0 && anchors?market_choice(identity,8,MARKET_HEAD_LOOKS):0);
 glUniform1f(glGetUniformLocation(model->program,"skinTile"),(float)model->skin_tile);
 glUniform3fv(glGetUniformLocation(model->program,"hairColor"),1,market_hair_swatch(identity));
 int shopper=kind==0 && anchors;
 float mass=((int)market_choice(identity,10,101)-34)/54.f;
 if(mass>0.f)mass*=.42f;
 if(shopper)anchors[0][0]-=.080f*mass; /* Both baked grips are the left hand. */
 glUniform4f(glGetUniformLocation(model->program,"shape"),shopper?mass:0.f,
             shopper?((int)market_choice(identity,14,101)-38)/63.f:0.f,
             shopper?((int)market_choice(identity,15,101)-31)/62.f:0.f,
             shopper?((int)market_choice(identity,16,101)-46)/96.f:0.f);
 glUniform1i(glGetUniformLocation(model->program,"glasses"),shopper?market_choice(identity,17,6):0);
 glUniform1i(glGetUniformLocation(model->program,"wristwatch"),shopper && !shell && market_choice(identity,19,4)==0);
 glUniform1i(glGetUniformLocation(model->program,"necklace"),shopper && !shell && !duty?market_choice(identity,18,5)%3:0);
 glUniform1f(glGetUniformLocation(model->program,"face"),face);
 glUniform1i(glGetUniformLocation(model->program,"pantCut"),market_choice(identity,3,6));
 glUniform1i(glGetUniformLocation(model->program,"shoeCut"),market_choice(identity,5,6));
 glUniform3fv(glGetUniformLocation(model->program,"trousers"),1,market_dyes[market_choice(identity,4,20)]);
 glUniform3fv(glGetUniformLocation(model->program,"footwear"),1,market_dyes[market_choice(identity,6,20)]);
 glUniform3fv(glGetUniformLocation(model->program,"coat"),1,coat);
 if(duty>=10){
  struct workstroke w=field_stroke(duty,clock,progress);
  float reach=duty==10 || duty==17 || duty==15?0.f:.105f;
  float span=reach?.045f:.201f;
  if(duty==10 || duty==17)w.y-=.123f; /* Support the bark from below. */
  float dy=reach*sinf(w.pitch),dz=reach*cosf(w.pitch);
  glUniform3fv(glGetUniformLocation(model->program,"restHand"),1,model->attachments[12][0]);
  glUniform3f(glGetUniformLocation(model->program,"gripLeft"),-span,w.y+dy,w.z-dz);
  glUniform3f(glGetUniformLocation(model->program,"gripRight"),span,w.y-dy,w.z+dz);
  glUniform1f(glGetUniformLocation(model->program,"workLean"),w.lean);
  glUniform3f(glGetUniformLocation(model->program,"task"),1.f,1.f,2.f);
  duty=motion?0:6;
 }else{
 int carrying=duty>=7;
 if(carrying)duty=duty==9?0:3;
 float effort=duty && duty!=3 && pose>=12.f && pose<14.f && !rig?1.f:0.f;
 float beat=clock*(duty==6?5.f:3.2f)+identity%13;
 glUniform3f(glGetUniformLocation(model->program,"task"),
             carrying?.87f:effort*(.76f+.23f*sinf(beat)),carrying?.87f:effort*(.68f+.27f*cosf(beat)),carrying);
 }
 glUniform1i(glGetUniformLocation(model->program,"worker"),duty?duty:kind==1);
 if(lod && model->walk_mesh){
  size_t offset=lod==2?model->walk_count[0]*sizeof(uint32_t):0;
  glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,model->walk_mesh);
  glDrawElements(GL_TRIANGLES,model->walk_count[lod-1],GL_UNSIGNED_INT,(const void *)offset);
 }else glDrawElements(GL_TRIANGLES,model->ni,GL_UNSIGNED_INT,0);
 glUseProgram(0);glPopAttrib();glPopClientAttrib();
 glBindBuffer(GL_ARRAY_BUFFER,previous);glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,index);
}

static void market_person_draw(struct posed_person *model,int kind,float pose,const float *coat,float face,unsigned identity,float anchors[2][3],const float *motion,const float *rig,int shell){
 market_person_render(model,kind,pose,coat,face,identity,anchors,motion,rig,shell,0,0,0);
}
