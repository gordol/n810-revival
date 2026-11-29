import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import family_launch as launcher


class FamilyLaunchTests(unittest.TestCase):
    def test_failed_trial_returns_to_previous_home_once(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            state={'good':'old','tag':'v1.0.0'}
            with patch.object(launcher,'launch',side_effect=[2,1]) as launch:
                self.assertEqual(launcher.play(root,state,'v1.1.0','new','car'),1)
            self.assertEqual(launch.call_args_list[1].args,(root/'old',True,None))
            self.assertEqual(json.loads((root/'state.json').read_text()),
                             {'good':'old','tag':'v1.0.0','failed':'v1.1.0'})

    def test_clean_exit_promotes_staged_release(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            with patch.object(launcher,'launch',return_value=0):
                self.assertEqual(launcher.play(root,{},'v1.0.0','new',None),0)
            self.assertEqual(json.loads((root/'state.json').read_text()),{'tag':'v1.0.0','good':'new'})

    def test_fetch_tag_in_separate_checkout_and_reject_older_release(self):
        import subprocess
        with tempfile.TemporaryDirectory() as name:
            parent=Path(name)
            repo=parent/'source'
            upstream=parent/'upstream'
            launches=parent/'managed'
            launches.mkdir()
            def git(*args, cwd=None):
                return subprocess.check_output(['git',*args],cwd=cwd,text=True,stderr=subprocess.PIPE).strip()
            git('init',str(upstream))
            for version in (1,2):
                (upstream/'version').write_text(str(version))
                git('add','version',cwd=upstream)
                git('-c','user.name=Test','-c','user.email=test@example.org','commit','-m',str(version),cwd=upstream)
                git('tag',f'v1.{version}.0',cwd=upstream)
            git('clone',str(upstream),str(repo))
            git('checkout','v1.1.0',cwd=repo)
            (repo/'version').write_text('local edit')
            real_git=launcher.git
            with patch.object(launcher,'REPO',str(upstream)), patch.object(launcher,'git',
                    side_effect=lambda *args,cwd=repo:real_git(*args,cwd=cwd)):
                commit=launcher.staged(launches,{},'v1.2.0')
                self.assertEqual((launches/commit/'version').read_text(),'2')
                self.assertEqual((repo/'version').read_text(),'local edit')
                self.assertIsNone(launcher.staged(launches,{'good':commit,'tag':'v1.2.0'},'v1.1.0'))
