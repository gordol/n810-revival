/* One bounded mono speech stream and independent transient street sounds.
   Only the SDL callback advances playback. No file access or allocation here. */
struct street_mix {
 int16_t speech[5*22050+1];
 int at,end,half_rate;
 float gain,pan,step[2],bell[2],strike,ring;
 float rain,roof,drop,drop_speed,drop_phase,drop_pan,sole;
};

/* Filter the steady bed, then let individual impacts ring and decay.
   No model, file access or audio-thread allocation. */
static void street_rain(struct street_mix *m,float noise,float exposure,int cabin,float swipe,float *signal,float *side){
 m->rain+=.16f*(noise-m->rain);
 m->roof+=.055f*(m->rain-m->roof);
 if(noise>.996f && m->drop<.009f){
  m->drop=.035f+.02f*m->rain;
  m->drop_speed=(cabin?.113f:.32f)+.13f*m->rain;
  m->drop_phase=0.f;
  m->drop_pan=2.f*m->roof;
 }
 float tap=m->drop*sinf(m->drop_phase);
 m->drop_phase+=m->drop_speed;
 m->drop*=cabin?.996f:.990f;
 float bed=cabin?(.067f+.026f*swipe)*m->roof:.078f*m->rain+.035f*m->roof;
 *signal+=exposure*(bed+tap);
 *side+=exposure*tap*m->drop_pan;
}

static void street_sample(struct street_mix *m,float noise,float low,float *signal,float *side){
 /* Keep weather and traffic continuous across words and pauses. */
 if(m->at<m->end){
  int i=m->half_rate?m->at/2:m->at;
  float value=m->speech[i];
  if(m->half_rate && (m->at&1))value=(value+m->speech[i+1])*.5f;
  value*=m->gain/32768.f;
  *signal+=value;
  *side+=value*m->pan;
  m->at++;
 }
 if(m->step[0]+m->step[1]>.0001f){
  /* A short heel thump followed by a quieter scrape at toe-off. */
  m->sole+=.22f*(noise-m->sole);
  float toe=fmaxf(0.f,1.f-fabsf(m->strike-1.45f)*1.9f);
  float heel=(sinf(m->strike*38.f)*.057f+low*.28f)/(1.f+5.f*m->strike)+toe*.16f*m->sole;
  m->strike+=.001f;
  *signal+=heel*(m->step[0]+m->step[1])*.5f;
  *side+=heel*(m->step[1]-m->step[0])*.5f;
  for(int i=0;i<2;i++)m->step[i]*=.99945f;
 }
 if(m->bell[0]+m->bell[1]>.0001f){
  float chime=.053f*sinf(m->ring)+.032f*sinf(1.49f*m->ring);
  m->ring+=.281f;
  *signal+=chime*(m->bell[0]+m->bell[1])*.5f;
  *side+=chime*(m->bell[1]-m->bell[0])*.5f;
  for(int i=0;i<2;i++)m->bell[i]*=.99968f;
 }
}
