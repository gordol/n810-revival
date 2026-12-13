"""Exercise the speech boundary with a tiny local protocol fixture."""
from pathlib import Path
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'tools')]
from pnw.speech_cache import ClipCache
from pnw.street_life import load_voices
from pnw.street_voices import configured_pack,phrase,SpeechPCM,Narrator
from voice_lab import audition,greetings

HELPER="""#!/usr/bin/env python3
import sys
for line in sys.stdin:
    n,pace,text=line.split(' ',2)
    pcm=bytes((int(n),int(float(pace)*100)))*128
    sys.stdout.buffer.write(len(pcm).to_bytes(4,sys.byteorder)+pcm)
    sys.stdout.buffer.flush()
"""


class PackTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.enterContext(patch.dict(os.environ,POCKET_TTS=tmp.name,XDG_CACHE_HOME=tmp.name))
        self.helper=self.path/'speak'
        self.helper.write_text(HELPER)
        self.helper.chmod(0o700)
        self.manifest=self.path/'voices.json'
        self.manifest.write_text(json.dumps(dict(version='toy-1',cast=[[6],[8]],player=3)))

    def test_selected_pack_and_restart_with_no_helper_spawn_on_hit(self):
        pack=configured_pack()
        self.assertEqual([phrase(k,'hello' if k else 'plans',pack=pack)[0] for k in (0,1,2)],[3,8,6])
        for restart in (False,True):
            _,n=load_voices()
            try:
                request=phrase(1,'hello',pack=n.pack)
                self.assertIsNone(n.request(request))
                n.job.result(timeout=5)
                pcm=n.request(request)
                self.assertIsInstance(pcm,SpeechPCM)
                self.assertEqual(pcm[0],8)
                self.assertEqual(n.process is None,restart)
            finally:n.close()
        self.helper.write_text(HELPER+'\n')
        self.assertNotEqual(configured_pack().version,pack.version)

    def test_broken_or_disabled_pack_keeps_bundled_audio(self):
        for bad in ('{','[]','{"version":"bad","cast":[[],[]]}'):
            self.manifest.write_text(bad)
            with patch('sys.stderr'):
                bank,n=load_voices()
                self.assertIsNone(n)
                self.assertIn('awb/greet',bank)
        with patch.dict(os.environ,POCKET_TTS='bundled'):
            self.assertIsNone(configured_pack())

    def test_budget_identity_corruption_and_cache_failure(self):
        path=self.path/'cache'
        a=ClipCache(path,'model-1',8)
        first=(1,100,'Hello.')
        self.assertTrue(a.put(first,b'abcd'))
        for key in [(1,100,'Hi.'),(1,101,'Hello.'),(2,100,'Hello.')]:
            self.assertIsNone(a.get(key))
        self.assertIsNone(ClipCache(path,'model-2').get(first))
        a.put('second',b'efgh')
        self.assertEqual(a.get(first),b'abcd')
        a.put('third',b'ijkl')
        self.assertIsNone(a.get('second'))
        with sqlite3.connect(path) as db:db.execute("UPDATE clips SET crc=-1")
        db.close()
        self.assertIsNone(a.get(first))
        path.write_bytes(b'bad')
        self.assertFalse(a.put(first,b'abcd'))
        reader=Narrator(configured_pack(),disk=a)
        self.addCleanup(reader.close)
        self.assertEqual(reader._resolve(first)[0],1)

    def test_offline_tool_uses_every_voice_and_game_greetings(self):
        pack=configured_pack()
        with patch('builtins.print'):
            rows=audition(pack,ClipCache(self.path/'cache',pack.version),self.path)
        self.assertEqual({r['speaker'] for r in rows},{3,6,8})
        self.assertEqual(len(list(self.path.glob('*.wav'))),9)
        self.assertIn(phrase(17,'hello',pack=pack),set(greetings(pack)))
