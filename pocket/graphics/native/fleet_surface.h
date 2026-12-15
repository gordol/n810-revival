/* Material pass for indexed vehicles and the ferries' immediate-mode steelwork. */
static GLuint fleet_surface_program(void){
 const char *vertex="#version 120\n"
  "varying vec3 at,eye,normal,up;varying vec4 base;"
  "uniform float trailerGrade,crushAxle;uniform vec2 wheelTurn;uniform int finish;"
  "void main(){vec4 vertex=gl_Vertex;vec3 n=gl_Normal;vec2 hub=gl_MultiTexCoord0.xy;"
  "if(finish>=0 && hub.x>0.){mat2 roll=mat2(wheelTurn.x,wheelTurn.y,-wheelTurn.y,wheelTurn.x);"
  "vertex.yz=hub+roll*(vertex.yz-hub);n.yz=roll*n.yz;}"
  // Move a damaged wheel as one piece about its axle, keeping it in its wheel well.
  "if(crushAxle>0. && finish>=0 && hub.x>0.)vertex.z-=.65*max(0.,hub.y-crushAxle+.5);"
  "if(crushAxle>0. && finish>=0 && hub.x<=0.){float fold=max(0.,vertex.z-crushAxle+.5);"
  "vertex.z-=fold*.65;vertex.y+=min(fold,.9)*(.16+.15*cos(vertex.x*6.+vertex.z*9.));}"
  "vertex.y+=min(0.,vertex.z-2.7)*trailerGrade;at=vertex.xyz;eye=(gl_ModelViewMatrix*vertex).xyz;"
  "up=normalize(gl_ModelViewMatrix[1].xyz);normal=gl_NormalMatrix*n;"
  "base=gl_Color;gl_Position=gl_ModelViewProjectionMatrix*vertex;}";
 const char *fragment="#version 120\n"
  "varying vec3 at,eye,normal,up;varying vec4 base;uniform int finish;uniform vec3 turnLamps;uniform float day,hazeDensity;"
  "uniform int partPass;uniform vec4 partBounds;"
  "void main(){if(partPass!=0){bool moving;"
  "if(abs(partPass)==2)moving=at.z>.38 && (finish!=10 && finish!=11);"
  "else {float side=sign(partBounds.x);moving=at.x*side>abs(partBounds.x)*.73 && at.z>partBounds.y"
  " && at.z<partBounds.z && at.y>.40 && at.y<partBounds.w && (finish==1 || at.y<partBounds.w-.065);}"
  "if(moving!=(partPass>0))discard;}bool ship=finish==-1;vec3 n=finish<0?normalize(cross(dFdx(eye),dFdy(eye))):normalize(normal);"
  "vec3 v=normalize(-eye);if(dot(n,v)<0.)n=-n;"
  "bool pane=finish==1 || (ship && base.b>base.r*1.35 && base.r<.25);"
  "bool metal=finish==15 || finish==21;bool paint=finish==10 || finish==11;"
  "vec3 l=normalize(gl_LightSource[0].position.xyz);float sun=max(0.,dot(n,l));"
  "float facing=clamp(dot(n,v),0.,1.);float fres=pow(1.-facing,5.);"
  "vec3 r=reflect(-v,n);float alt=dot(r,up);"
  "vec3 env=mix(vec3(.12,.15,.14),vec3(.70,.78,.82),smoothstep(-.16,.035,alt));"
  "env=mix(env,vec3(.26,.48,.68),smoothstep(.04,.88,alt));"
  "float clear=gl_LightSource[0].diffuse.r;"
  "vec3 c=base.rgb*(mix(vec3(.52,.59,.68),vec3(.78,.81,.84),1.-clear)+.11*dot(n,up)"
  "+mix(vec3(1.,.62,.37),vec3(1.,.92,.80),day)*(.70*clear*sun));"
  // Filter the pressed ribs as their pixel footprint grows. Use object coordinates
  // so paint and rust stay attached as the wagon moves or rounds a curve.
  "if(finish==-3){float u=(abs(at.x)>1.20?at.z:at.x);float rib=u*27.;"
  "float detail=1.-smoothstep(.35,2.8,fwidth(rib));"
  "float fold=clamp(2.8*sin(rib),-1.,1.);float grain=sin(u*12.+sin(at.y*5.))*sin(at.y*19.+u);"
  "float streak=smoothstep(.48,.92,sin(u*11.+1.2*sin(u*4.)))*exp(-2.6*mod(max(0.,at.y),2.59));"
  "c*=1.+detail*(.16*fold+.023*grain);c=mix(c,vec3(.27,.14,.075)*(.65+.35*sun),.22*streak*detail);}"

  "if(finish==-4){float aa=length(fwidth(at));float depth=smoothstep(1.3,3.7,at.y);"
  "float patch=sin(at.z*1.8+.38*sin(at.y*5.))+sin(at.z*.47-at.y*1.4);"
  "float dirt=.20*(1.-depth)+.11*smoothstep(.0,1.8,patch)*depth;"
  "float grille=(1.-smoothstep(.01,.13,aa))*step(3.16,at.y)*step(at.z,-3.85);"
  "c*=1.-dirt-.21*grille*(.5+.5*cos(at.y*69.));}"
  "float spec=pow(max(0.,dot(n,normalize(v+l))),pane?100.:metal?70.:paint?54.:18.);"
  "float coat=pane?.39:metal?.59:paint?.14:ship?.075:.025;"
  "c=mix(c,env,coat*(.44+1.4*fres))+vec3(1.,.94,.83)*spec*coat;"
  "if(ship && !pane){vec2 uv=abs(dot(n,up))>.85?at.xz:vec2(at.z+at.x*.22,at.y);"
  "vec2 f=abs(fract(uv/vec2(4.8,1.55)+.5)-.5)*vec2(4.8,1.55);"
  "float aa=max(.006,max(fwidth(uv.x),fwidth(uv.y)));"
  "float seam=(1.-smoothstep(0.,aa+.012,min(f.x,f.y)))*(.012/(aa+.012));"
  "float grain=sin(uv.x*14.+sin(uv.y*3.))*(1.-smoothstep(.025,.16,aa));"
  "c*=1.-.13*seam+.014*grain;"
  "float tide=1.-smoothstep(.12,.58,abs(at.y-.32));c=mix(c,vec3(.12,.16,.12),.21*tide);}"
  "c*=mix(vec3(.23,.31,.43),vec3(1.),day);"
  // Reflected amber on the roof and ladder while the two beacons flash.
  "if(finish==-5){vec3 d=vec3(abs(at.x),at.yz)-vec3(.55,2.22,.29);"
  "c+=base.rgb*vec3(1.,.42,.06)*(.66-.44*day)/(1.+5.*dot(d,d));}"
  "if(finish==13)c=max(c,base.rgb*.70);if(finish==14 && base.r>.95)c=base.rgb;"
  "if((finish==13 || finish==14) && abs(at.x)>turnLamps.z && (at.x<0.?turnLamps.x:turnLamps.y)>.5)"
  "c=vec3(1.,.53,.015);"
  "vec3 fog=mix(vec3(.095,.13,.20),vec3(.68,.80,.86),day);"
  "gl_FragColor=vec4(mix(fog,c,exp(-length(eye)*hazeDensity)),1.);}";
 GLuint vs=wildlife_shader(GL_VERTEX_SHADER,vertex);
 if(!vs)return 0;
 GLuint fs=wildlife_shader(GL_FRAGMENT_SHADER,fragment);
 if(!fs){glDeleteShader(vs);return 0;}
 GLuint program=glCreateProgram();glAttachShader(program,vs);glAttachShader(program,fs);
 glLinkProgram(program);glDeleteShader(vs);glDeleteShader(fs);
 GLint linked;glGetProgramiv(program,GL_LINK_STATUS,&linked);
 if(!linked){glDeleteProgram(program);return 0;}
 return program;
}
