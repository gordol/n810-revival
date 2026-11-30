/* Material pass for indexed vehicles and the ferries' immediate-mode steelwork. */
static GLuint fleet_surface_program(void){
 const char *vertex="#version 120\n"
  "varying vec3 at,eye,normal,up;varying vec4 base;"
  "uniform float trailerGrade;void main(){vec4 vertex=gl_Vertex;vertex.y+=min(0.,vertex.z-2.7)*trailerGrade;at=vertex.xyz;eye=(gl_ModelViewMatrix*vertex).xyz;"
  "up=normalize(gl_ModelViewMatrix[1].xyz);normal=gl_NormalMatrix*gl_Normal;"
  "base=gl_Color;gl_Position=gl_ModelViewProjectionMatrix*vertex;}";
 const char *fragment="#version 120\n"
  "varying vec3 at,eye,normal,up;varying vec4 base;uniform int finish;uniform float day;"
  "void main(){bool ship=finish<0;vec3 n=ship?normalize(cross(dFdx(eye),dFdy(eye))):normalize(normal);"
  "vec3 v=normalize(-eye);if(dot(n,v)<0.)n=-n;"
  "bool pane=finish==1 || (ship && base.b>base.r*1.35 && base.r<.25);"
  "bool metal=finish==15 || finish==21;bool paint=finish==10 || finish==11;"
  "vec3 l=normalize(gl_LightSource[0].position.xyz);float sun=max(0.,dot(n,l));"
  "float facing=clamp(dot(n,v),0.,1.);float fres=pow(1.-facing,5.);"
  "vec3 r=reflect(-v,n);float alt=dot(r,up);"
  "vec3 env=mix(vec3(.12,.15,.14),vec3(.70,.78,.82),smoothstep(-.16,.035,alt));"
  "env=mix(env,vec3(.26,.48,.68),smoothstep(.04,.88,alt));"
  "vec3 c=base.rgb*(.56+.17*dot(n,up)+.42*sun);"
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
  "if(finish==13 || finish==14)c=max(c,base.rgb*.70);gl_FragColor=vec4(c,1.);}";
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
