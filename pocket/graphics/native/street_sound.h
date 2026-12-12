/* One bounded mono speech stream and independent transient street sounds.
   Only the SDL callback advances playback. No file access or allocation here. */
struct street_mix {
 int16_t speech[3*11025+1];
 int at,end;
 float duck,gain,pan,step[2],bell[2],strike,ring;
};

static void street_sample(struct street_mix *m,float noise,float low,float *signal,float *side){
 /* Smooth the background down under speech and fade back after the line. */
 if(m->at<m->end || m->duck>.0001f){
  m->duck+=m->at<m->end?.002f*(.74f-m->duck):-.00016f*m->duck;
  *signal*=1.f-m->duck;
  *side*=1.f-m->duck;
 }
 if(m->at<m->end){
  int i=m->at/2;
  float value=m->speech[i];
  if(m->at&1)value=(value+m->speech[i+1])*.5f;
  value*=m->gain/32768.f;
  *signal+=value;
  *side+=value*m->pan;
  m->at++;
 }
 if(m->step[0]+m->step[1]>.0001f){
  float heel=sinf(m->strike)*.085f+low*.38f+noise*.038f;
  m->strike+=.034f;
  *signal+=heel*(m->step[0]+m->step[1])*.5f;
  *side+=heel*(m->step[1]-m->step[0])*.5f;
  for(int i=0;i<2;i++)m->step[i]*=.9986f;
 }
 if(m->bell[0]+m->bell[1]>.0001f){
  float chime=.053f*sinf(m->ring)+.032f*sinf(1.49f*m->ring);
  m->ring+=.281f;
  *signal+=chime*(m->bell[0]+m->bell[1])*.5f;
  *side+=chime*(m->bell[1]-m->bell[0])*.5f;
  for(int i=0;i<2;i++)m->bell[i]*=.99968f;
 }
}
