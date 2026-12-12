/* SDL calls the mixer independently of rendering and terrain preparation. */
static float animal_call(int voice,int sample,float noise){
 /* Repeated notes with rounded attacks. The crow has a noisy harmonic edge,
    the owl a low sustained vowel, the small mammals short rising chips. */
 const float spacing[]={0,.43f,.51f,.29f,.17f};
 const float duration[]={0,.26f,.35f,.17f,.075f};
 float t=fmodf(sample/22050.f,spacing[voice]),length=duration[voice];
 if(t>=length)return 0;
 float env=sinf(3.141593f*t/length);
 float base=voice==1?660.f:voice==2?340.f:voice==3?2200.f:3100.f;
 float glide=voice==1?-440.f:voice==2?-85.f:voice==3?1250.f:2100.f;
 float phase=6.2831853f*(base*t+.5f*glide*t*t);
 float note=sinf(phase);
 if(voice==1)note=.60f*note+.26f*sinf(phase*2)+.14f*noise;
 return env*env*note*fminf(1.f,(22050-sample)/882.f);
}

static void SDLCALL mix_walk_sound(void *ptr,Uint8 *stream,int bytes){
 struct gpu_scene *s=ptr;
 int16_t *samples=(int16_t *)stream;
 float river=s->river_level,gain=s->animal_gain,wind=s->wind_level,skis=s->ski_level;
 int channels=s->sound_channels==2?2:1;
 for(int i=0;i+channels<=bytes/(int)sizeof(*samples);i+=channels){
  float side=0.f;
  s->river_seed=s->river_seed*1664525u+1013904223u;
  float noise=((int)(s->river_seed>>16)-32768)/32768.f;
  s->river_low+=.065f*(noise-s->river_low);
  float signal=river*(s->river_low*.40f+noise*.0325f);
  if(s->engine_hz>0.f){
   s->engine_pitch+=.001f*(s->engine_hz-s->engine_pitch);
   s->engine_phase=fmodf(s->engine_phase+6.2831853f*s->engine_pitch/22050.f,6.2831853f);
   float phase=s->engine_phase;
   if(s->rotor){
    float blade=.5f+.5f*cosf(phase);
    signal+=blade*blade*blade*(.18f+.72f*s->river_low)+.045f*sinf(3*phase);
   }else if(s->electric_drive){
    signal+=.038f*sinf(phase)+.012f*sinf(2*phase);
   }else{
    float exhaust=.5f+.5f*sinf(phase);
    signal+=(.78f+.66f*s->engine_load)*(.16f*sinf(phase)+.038f*sinf(2*phase)+(.18f+.32f*exhaust)*s->river_low);
   }
  }
  if(s->rail_gain>.001f){
   s->rail_phase=fmodf(s->rail_phase+1.f/22050.f,1.f);
   float t=s->rail_phase;
   float click=expf(-48.f*fmodf(t,.5f))+expf(-48.f*fmodf(t+.39f,.5f));
   signal+=s->rail_gain*(.15f*sinf(6.283185f*37.f*t)+(.40f+.9f*click)*s->river_low+.09f*click*noise);
  }
  if(s->flyby_gain>.001f){
   s->flyby_phase=fmodf(s->flyby_phase+s->flyby_hz*6.2831853f/22050.f,6.2831853f);
   signal+=s->flyby_gain*(.12f*sinf(s->flyby_phase)+.48f*s->river_low+.06f*noise);
  }
  if(s->rain_exposure>0.f){
   float drop=fmaxf(0.f,noise-.86f);
   signal+=s->rain_exposure*(s->enclosed?(.20f*s->river_low+.38f*drop+.065f*s->blade_swipe*s->river_low):
                               (.04f*noise+.085f*s->river_low));
  }
  signal+=s->street_traffic*(s->enclosed?.16f:.40f)*(s->river_low+s->rain_exposure*.12f*noise);
  if(s->passing_gain>0.f){
   s->passing_phase=fmodf(s->passing_phase+.033f*s->passing_ratio,6.2831853f);
   float motor=s->passing_gain*(s->enclosed?.52f:1.f)*(.14f*sinf(s->passing_phase)+.5f*s->river_low);
   /* Smooth changes of the nearest audible car. Keep the summed mono
    * signal, including the tunnel return, independent of head angle. */
   s->passing_pan+=.002f*(s->passing_side-s->passing_pan);
   side=.78f*motor*s->passing_pan;
   signal+=motor;
  }
  if(skis<0.f){
   s->tyre_phase=fmodf(s->tyre_phase+(.28f+.045f*s->river_low),6.2831853f);
   signal-=skis*(.10f*sinf(s->tyre_phase)+.03f*sinf(3*s->tyre_phase)+.04f*noise);
  }
  if(s->crash_env>.001f){
   signal+=s->crash_env*(1.8f*s->river_low+.32f*noise);
   s->crash_env*=.99952f;
  }
  if(s->siren){
   s->siren_cycle=fmodf(s->siren_cycle+.00012f,6.2831853f);
   s->siren_phase=fmodf(s->siren_phase+(800.f-260.f*cosf(s->siren_cycle))*6.2831853f/22050.f,6.2831853f);
   signal+=.14f*sinf(s->siren_phase)+.036f*sinf(3*s->siren_phase);
  }
  if(s->horn_env>.001f){
   s->horn_phase=fmodf(s->horn_phase+.03135f,6.2831853f);
   signal+=s->horn_env*(.13f*sinf(s->horn_phase*4)+.11f*sinf(s->horn_phase*5));
   s->horn_env*=.9997f;
  }
  if(wind>0.f){
   s->wind_low+=.024f*(noise-s->wind_low);
   s->wind_gust+=.00010f*(noise-s->wind_gust);
   float gust=.65f+fminf(.7f,55.f*fabsf(s->wind_gust));
   signal+=wind*gust*(.85f*s->wind_low+.19f*s->river_low);
   s->snow_gain+=.0025f*(fmaxf(0.f,skis)-s->snow_gain);
   signal+=s->snow_gain*(.17f*(noise-s->river_low)+.38f*s->river_low);
   signal+=s->landing_env*(1.6f*s->river_low+.08f*noise);
   s->landing_env*=.9993f;
  }
  if(s->animal_voice){
   signal+=.24f*gain*animal_call(s->animal_voice,s->animal_sample,noise);
   if(++s->animal_sample>=22050)s->animal_voice=0;
  }
  if(s->river_cue){
   int part=s->river_note/3308;
   float t=(s->river_note%3308)/22050.f;
   const float notes[]={523.25f,659.25f,783.99f,1046.5f};
   float hz=notes[s->river_cue==4?part:(s->river_cue-1)];
   signal+=.13f*sinf(6.2831853f*hz*t)*expf(-22.f*t)*fminf(1.f,t*140.f);
   if(++s->river_note>=3308*(s->river_cue==4?4:1)){s->river_cue=0;s->river_note=0;}
  }
  if(s->road_noise>0.f){
   float texture=.24f*s->river_low+.035f*noise;
   if(s->road_grit>.8f)texture+=fmaxf(0.f,noise-.88f)*1.8f;
   else if(s->road_grit<0.f)texture=.19f*s->river_low;
   else texture+=.17f*s->road_grit*noise;
   signal+=texture*s->road_noise*(s->enclosed?.57f:1.f);
  }
  if(s->echo_target>0 || s->echo_mix>.0001f){
   s->echo_mix+=.00045f*(s->echo_target-s->echo_mix);
   float bounce=s->echo[s->echo_at];
   s->echo[s->echo_at]=(signal+.43f*bounce)*s->echo_mix;
   s->echo_at=(s->echo_at+1)%(sizeof(s->echo)/sizeof(s->echo[0]));
   signal+=.33f*s->echo_mix*bounce;
  }
  street_sample(&s->street,noise,s->river_low,&signal,&side);
  if(channels==2){
   samples[i+1]=(int16_t)(fmaxf(-1.f,fminf(1.f,signal+side))*32767.f);
   signal-=side;
  }
  samples[i]=(int16_t)(fmaxf(-1.f,fminf(1.f,signal))*32767.f);
 }
}

struct road_mix { float load,grit,noise,ratio,tunnel,side; };

static int walk_sound(void *ptr,int enabled,int cue,float river,int voice,float gain,
                      float wind,float skis,int landed,float engine,float passing,int honk,int siren,int electric_drive,int rotor,const struct road_mix *road){
 struct gpu_scene *s=ptr;
 if(!s)return -1;
 if(!enabled){
  if(s->river_audio){SDL_CloseAudioDevice(s->river_audio);s->river_audio=0;}
  s->street.end=0;s->street.step[0]=s->street.step[1]=s->street.bell[0]=s->street.bell[1]=0;
  s->river_cue=s->river_note=s->animal_voice=0;
  s->echo_mix=0.f;memset(s->echo,0,sizeof(s->echo));
  s->wind_low=s->wind_gust=s->snow_gain=s->landing_env=s->horn_env=s->crash_env=0.f;return 0;
 }
 int opening=!s->river_audio;
 if(opening){
  if(s->river_audio_failed)return -1;
  SDL_AudioSpec want;SDL_zero(want);want.freq=22050;want.format=AUDIO_S16SYS;
  want.samples=1024;want.callback=mix_walk_sound;want.userdata=s;
  if(SDL_WasInit(SDL_INIT_AUDIO)||SDL_InitSubSystem(SDL_INIT_AUDIO)==0){
   for(want.channels=2;want.channels;want.channels--){
    s->river_audio=SDL_OpenAudioDevice(NULL,0,&want,NULL,0);
    if(s->river_audio){s->sound_channels=want.channels;break;}
   }
  }
  if(!s->river_audio){s->river_audio_failed=1;return -1;}
 }
 SDL_LockAudioDevice(s->river_audio);
 s->siren=siren;s->electric_drive=electric_drive;s->rotor=rotor;
 s->engine_hz=engine;s->passing_gain=passing;
 s->road_noise=road?road->noise:0.f;s->engine_load=road?road->load:0.f;
 s->road_grit=road?road->grit:0.f;s->passing_ratio=road?road->ratio:1.f;
 s->echo_target=road?road->tunnel:0.f;
 s->passing_side=road?road->side:0.f;
 if(honk>0)s->horn_env=1.f;
 if(honk<0)s->crash_env=fminf(1.f,-honk*.01f);
 s->river_level=river;s->animal_gain=gain;s->wind_level=wind;s->ski_level=skis;
 if(voice>=1&&voice<=4){s->animal_voice=voice;s->animal_sample=0;}
 if(landed)s->landing_env=1.f;
 if(cue>=1&&cue<=4){s->river_cue=cue;s->river_note=0;}
 SDL_UnlockAudioDevice(s->river_audio);
 if(opening)SDL_PauseAudioDevice(s->river_audio,0);
 return 0;
}

int pocket_scene_river_sound(void *ptr,int enabled,int cue,float river,int voice,float gain){
 return walk_sound(ptr,enabled,cue,river,voice,gain,0.f,0.f,0,0.f,0.f,0,0,0,0,NULL);
}

int pocket_scene_summit_sound(void *ptr,int enabled,float wind,float skis,int landed){
 return walk_sound(ptr,enabled,0,0.f,0,0.f,wind,skis,landed,0.f,0.f,0,0,0,0,NULL);
}

int pocket_scene_road_sound(void *ptr,int enabled,float speed,int motor,float passing,int honk,float brake,
                            float rpm,float load,float closing,float surface,float tunnel,float side){
 float velocity=fabsf(speed);
 int electric=motor&4;
 float firing=0.f;
 if(electric)firing=velocity>.2f?78.f+4.f*velocity:0.f;
 else if(motor&1){
  if(rpm>0.f)firing=rpm/30.f;
  else{
   /* Two-wheelers have no instrumented gearbox. */
   const float ratios[]={3.4f,2.25f,1.6f,1.22f,.97f,.78f};
   int gear=velocity<8?0:velocity<14?1:velocity<21?2:velocity<30?3:velocity<40?4:5;
   firing=fminf(110.f,31.f+velocity*ratios[gear]*1.6f);
  }
 }
 struct road_mix road={load,surface,fminf(1.f,velocity/29.f),
     343.f/(343.f-fmaxf(-95.f,fminf(95.f,closing))),tunnel,fmaxf(-1.f,fminf(side,1.f))};
 return walk_sound(ptr,enabled,0,0.f,0,0.f,fminf(.6f,velocity*.013f),-brake,0,firing,passing,honk,motor&2,electric,0,&road);
}

int pocket_scene_rotor_sound(void *ptr,int enabled,float airspeed,int climbing){
 return walk_sound(ptr,enabled,0,0.f,0,0.f,fminf(.45f,.08f+fabsf(airspeed)*.008f),0.f,0,climbing?23.f:21.f,0.f,0,0,0,1,NULL);
}

int pocket_scene_ferry_sound(void *ptr,int enabled,float load){
 return walk_sound(ptr,enabled,0,.08f+load*.12f,0,0.f,load*.08f,0.f,0,
                   23.f+load*13.f,0.f,0,0,0,0,NULL);
}

void pocket_scene_street_ambience(void *ptr,float rain,float traffic,int enclosed,float swipe,float flight_gain,float flight_hz,float rail_gain){
 struct gpu_scene *s=ptr;
 if(!s || !s->river_audio)return;
 SDL_LockAudioDevice(s->river_audio);
 s->rail_gain=rail_gain;s->flyby_gain=flight_gain;s->flyby_hz=flight_hz;
 s->rain_exposure=rain;s->street_traffic=traffic;s->enclosed=enclosed;s->blade_swipe=swipe;
 SDL_UnlockAudioDevice(s->river_audio);
}


/* PCM is copied during submission. Python can release the source immediately.
   A negative length cancels playback. Zero only updates the listener mix. */
int pocket_scene_street_sound(void *ptr,const void *pcm,int count,float gain,float pan,
                              float left,float right,float bell_l,float bell_r,int full_rate){
 struct gpu_scene *s=ptr;
 if(!s||!s->river_audio||count>5*22050||(count>0&&!pcm))return -1;
 SDL_LockAudioDevice(s->river_audio);
 struct street_mix *m=&s->street;
 if(count<0)m->end=0;
 if(count>0){
  memcpy(m->speech,pcm,count*sizeof(int16_t));
  m->speech[count]=0;m->at=0;m->half_rate=!full_rate;m->end=full_rate?count:2*count;
 }
 m->gain=gain;m->pan=pan;
 if(left+right>0.f){
  m->step[0]=left;m->step[1]=right;m->strike=0.f;
 }
 if(bell_l+bell_r>0.f){
  m->bell[0]=bell_l;m->bell[1]=bell_r;m->ring=0.f;
 }
 int playing=m->at<m->end;
 SDL_UnlockAudioDevice(s->river_audio);
 return playing;
}
