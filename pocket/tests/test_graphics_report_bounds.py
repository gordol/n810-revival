"""Long GUI runs retain bounded recent frames and durable failure summaries."""
import sys,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from full import Platform

class ReportBounds(unittest.TestCase):
 def test_default_does_not_collect_or_inspect_frame_history(self):
  p=Platform('unused','unused')
  p.record_frame() # No host/registry exists: disabled diagnostics must not inspect them.
  self.assertEqual(p.report,{})
 def test_live_frame_timing_counts_waits_and_starts_a_new_window(self):
  import io,json,os
  from unittest.mock import patch
  with patch.dict(os.environ,POCKET_FRAME_STATS="1"),patch("sys.stderr",new_callable=io.StringIO) as log:
   p=Platform('unused','unused')
   p.sample_frame(0.,1.)
   for i in range(1,61):
    end=1.+i*.025+(.1 if i==60 else 0.)
    p.sample_frame(end-(.018 if i==45 else .01),end)
   stats=json.loads(log.getvalue().removeprefix("POCKET_FRAME_STATS "))
   self.assertEqual(stats,dict(frames=60,fps=37.5,interval_ms_p50=25.,interval_ms_p95=25.,
                               max_ms=125.,compose_present_ms_p50=10.,
                               max_frame_before_compose_ms=115.,max_frame_compose_present_ms=10.))
   self.assertEqual(p.frame_samples,[])
   p.sample_frame(end+.005,end+.025)
   self.assertEqual(len(p.frame_samples),1)
 def test_long_run_preserves_early_menu_and_failure_without_unbounded_history(self):
  p=Platform('unused','unused',diagnostics=True)
  form=SimpleNamespace(error='early construction failure')
  p.registry=SimpleNamespace(forms={'Example':form});p.host=SimpleNamespace(focus='First app',launcher_lines=['menu'])
  p.frames=1;p.record_frame()
  form.error='';p.host.launcher_lines=[]
  for i in range(2,10001):
   p.frames=i;p.host.focus='window-'+str(i);p.record_frame()
  self.assertEqual(len(p.report['history']),128)
  self.assertEqual(p.report['history'][0]['frame'],9873)
  self.assertEqual(p.report['history'][-1]['frame'],10000)
  self.assertEqual(p.report['history_dropped'],9872)
  self.assertTrue(p.report['menu_opened'])
  self.assertEqual(p.report['errors'],{'Example':'early construction failure'})
  self.assertEqual(len(p.report['activity']),64)
  self.assertIn('First app',p.report['activity'])

if __name__=='__main__':unittest.main()
