"""Offline casting, async speech and mixer tests. No downloads needed."""
from concurrent.futures import Future
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'graphics'))
from pnw.street_voices import CAST,Narrator,VoicePack,SpeechPCM,phrase,style
from pnw.street_life import StreetLife,OUTDOOR_WALKER


class VoiceTests(unittest.TestCase):
    def test_cast_tracks_actor_and_pace_not_weather_gear(self):
        keys=[OUTDOOR_WALKER|i for i in range(400)]
        self.assertEqual({style(k)[0] for k in keys},set(CAST[0]+CAST[1]))
        self.assertNotIn(style(0)[0],CAST[0]+CAST[1])
        for k in keys:
            self.assertEqual(style(k),style(k|1<<22|1<<18))
            self.assertIn(style(k)[0],CAST[k&1])
            self.assertLess(phrase(k,'bye')[1],phrase(k,'excuse')[1])
        self.assertNotEqual(phrase(keys[0],'walk',5),phrase(keys[0],'walk',0))

    def test_stale_clip_cannot_take_over_next_turn(self):
        with tempfile.TemporaryDirectory() as directory:
            n=Narrator(VoicePack(Path(directory),'test'))
            self.addCleanup(n.close)
            stale,fresh=Future(),Future()
            first,second=phrase(1,'hello'),phrase(2,'bye')
            with patch.object(n.pool,'submit',side_effect=[stale,fresh]) as submit:
                self.assertIsNone(n.request(first))
                self.assertIsNone(n.request(second))
                submit.assert_called_once()
                stale.set_result(SpeechPCM(b'old'))
                self.assertIsNone(n.request(second))
                fresh.set_result(SpeechPCM(b'new'))
                self.assertEqual(n.request(second),b'new')
                self.assertEqual(n.request(first),b'old')
                self.assertEqual(submit.call_count,2)

    def test_idle_model_released_but_cached_speech_retained(self):
        with tempfile.TemporaryDirectory() as directory:
            n=Narrator(VoicePack(Path(directory),'test'))
            self.addCleanup(n.close)
            n.process=proc=Mock()
            hello=phrase(2,'hello')
            n.cache[hello]=SpeechPCM(b'hello')
            with patch('pnw.street_voices.time.monotonic',side_effect=[10,69,71]):
                n.release_idle()
                n.release_idle()
                self.assertIs(n.process,proc)
                n.release_idle()
            self.assertIsNone(n.process)
            self.assertEqual(n.request(hello),b'hello')

    def test_oversize_utterance_is_only_a_single_line_miss(self):
        from io import BytesIO
        proc=Mock(stdin=BytesIO(),stdout=BytesIO(bytes(4)+(2).to_bytes(4,sys.byteorder)+b'hi'))
        n=Narrator.__new__(Narrator)
        n.process=proc
        n.closed=False
        with patch('pnw.street_voices.select.select',return_value=([proc.stdout],[],[])):
            self.assertEqual(n.render((1,100,'A long sentence.')),b'')
            self.assertEqual(n.render((1,100,'Hello.')),b'hi')

    def test_pending_voice_can_be_interrupted_and_failure_uses_fallback(self):
        st=StreetLife()
        key=OUTDOOR_WALKER|1
        st.bank={'awb/greet':b'fallback'}
        st.last=0.
        st.narrator=n=Mock()
        n.line.return_value=None
        def frame():
            st.update(None,[(0,0.,0.,2.,0.,3.,key)],(0.,0.,0.,0.),0.,(),None,0,False,True,True)
        with patch('pnw.street_life.submit',return_value=0) as play:
            st.target=(key,'walk',None)
            st.begin()
            frame()
            self.assertEqual(len(st.queue),2)
            st.stop()
            frame()
            play.assert_not_called()
            st.target=(key,'walk',None)
            st.begin()
            n.line.side_effect=EOFError('worker exited')
            with patch('sys.stderr'):frame()
            n.close.assert_called_once()
            self.assertIsNone(st.narrator)
            self.assertEqual(play.call_args.args[1],b'fallback')

    @unittest.skipUnless(shutil.which('cc'),'requires a C compiler')
    def test_ambient_stereo_gain_unchanged_through_speech_and_silence(self):
        source="""
#include <math.h>
#include <stdint.h>
#include "street_sound.h"
int main(void){
 static struct street_mix m;
 for(int half=0;half<=1;half++){
  m.at=0;m.end=22050;m.half_rate=half;m.gain=.5f;m.pan=-.5f;
  for(int j=0;j<22051;j++)m.speech[j]=8192;
  for(int i=0;i<44100;i++){
   float mono=.25f,side=-.125f;
   street_sample(&m,0,0,&mono,&side);
   float speech=i<22050?.125f:0;
   if(mono!=.25f+speech||side!=-.125f-.5f*speech)return 1;
  }
 }
 return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/'mix'
            subprocess.run(['cc','-I',root/'graphics/native','-x','c','-','-lm','-o',exe],
                           input=source,text=True,check=True)
            subprocess.run([exe],check=True)
