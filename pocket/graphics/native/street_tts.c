/* Optional helper built by make street-voices. One persistent model per walk.
 * stdin: speaker, speed and UTF-8 text. stdout: native byte count and mono
 * signed 16-bit samples at the game mixer's 22050 Hz. */
#include "c-api.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define RATE 22050
static int16_t pcm[5*RATE];

static int render(const SherpaOnnxGeneratedAudio *audio){
 if(!audio || !audio->samples || audio->sample_rate<1 || audio->n<2)return 0;
 int64_t count=(int64_t)(audio->n-1)*RATE/audio->sample_rate;
 if(count<1 || count>5*RATE)return 0;
 const float *x=audio->samples;
 double sum=0.,peak=0.;
 for(int i=0;i<audio->n;++i){
  sum+=x[i]*x[i];
  peak=fmax(peak,fabs(x[i]));
 }
 if(!isfinite(sum) || peak<.001)return 0;
 /* Balance voices without changing the gain of weather or traffic. */
 double gain=32767.*fmin(.72/peak,.115/sqrt(sum/audio->n));
 for(int i=0;i<count;++i){
  double pos=(double)i*audio->sample_rate/RATE;
  int j=(int)pos;
  double fade=fmin(1.,fmin(i,count-1-i)/110.);
  pcm[i]=(int16_t)(fade*gain*(x[j]+(pos-j)*(x[j+1]-x[j])));
 }
 return (int)(count*sizeof(*pcm));
}

int main(void){
 SherpaOnnxOfflineTtsConfig config={0};
 config.model.kokoro.model="model.int8.onnx";
 config.model.kokoro.voices="voices.bin";
 config.model.kokoro.tokens="tokens.txt";
 config.model.kokoro.data_dir="espeak-ng-data";
 config.model.kokoro.lexicon="lexicon-us-en.txt";
 config.model.kokoro.lang="en-us";
 config.model.provider="cpu";
 config.model.num_threads=2;
 config.max_num_sentences=1;
 const SherpaOnnxOfflineTts *tts=SherpaOnnxCreateOfflineTts(&config);
 if(!tts)return 1;
 char request[512];
 while(fgets(request,sizeof request,stdin)){
  int speaker,at=0;
  float speed;
  if(sscanf(request,"%d %f %n",&speaker,&speed,&at)!=2 || at<=0 ||
     speaker<0 || speaker>=SherpaOnnxOfflineTtsNumSpeakers(tts) ||
     !(speed>=.75f && speed<=1.3f))break;
  request[strcspn(request,"\r\n")]=0;
  const SherpaOnnxGeneratedAudio *audio=SherpaOnnxOfflineTtsGenerate(tts,request+at,speaker,speed);
  uint32_t size=render(audio);
  if(audio)SherpaOnnxDestroyOfflineTtsGeneratedAudio(audio);
  if(fwrite(&size,sizeof size,1,stdout)!=1 || fwrite(pcm,1,size,stdout)!=size || fflush(stdout))break;
 }
 SherpaOnnxDestroyOfflineTts(tts);
 return 0;
}
