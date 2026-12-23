import copy
import tempfile
import unittest
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import Mock,patch
from PIL import Image
from src.common import ROOT,Veto,read_json,opinion
from src.story import StoryRevision,normalize_story,validate_lines
from src.story_pipeline import build_reviewed_story,reserve_voice_render
from src.story_render import review_sample_times,storyboard_frames


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.plan={**normalize_story(read_json(ROOT/'content/story_bank.json')[2]),'mood':'bright'}
        self.slot='2026-12-22T18:00Z'
        self.ledger={'entries':{}}
        self.model=Mock(live=True)
        self.records=[]
        self.entry={'reviews':[]}
        self.qc=opinion('Quality Control','All supported body poses and captions align.',score=91,mode='model + deterministic checks')

    def pipeline(self,out,strategist,video,audio,render,frames,qc):
        strategist.return_value=(self.plan,opinion('Content Strategist','Original story.'))
        video.return_value=(self.plan,opinion('Visual Director','Supported movements.'))
        audio.return_value=(self.plan,opinion('Audio Director','Natural dialogue.'))

        def fake_render(plan,folder,seed,**kw):
            path=folder/'reel.mp4';path.write_bytes(b'candidate')
            return path,{'scene_timing':[]}
        render.side_effect=fake_render
        frames.return_value=[Path('a'),Path('b')]
        with patch('src.story_pipeline.quality.review_script',return_value=opinion('Quality Control preflight','Strong independent script.')):
            return build_reviewed_story(self.model,self.slot,self.ledger,{},out,False,self.entry,self.records.append,Mock())

    @patch('src.story_pipeline.quality.run_story')
    @patch('src.story_pipeline.storyboard_frames')
    @patch('src.story_pipeline.render_story')
    @patch('src.story_pipeline.audio.run_story')
    @patch('src.story_pipeline.video.run_story')
    @patch('src.story_pipeline.strategist.run_story')
    def test_veto_becomes_feedback_and_fresh_approved_candidate(self,strategist,video,audio,render,frames,qc):
        qc.side_effect=[StoryRevision('Visual action mismatch'),self.qc]
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            _,report,final=self.pipeline(out,strategist,video,audio,render,frames,qc)
            self.assertTrue(final.exists())
            self.assertTrue((out/'attempt-1'/'rejected-preview.mp4').exists())
            self.assertEqual(self.entry['approved_attempt'],2)
            self.assertEqual(report['score'],91)
            self.assertEqual(render.call_count,2)
            self.assertEqual(video.call_count,2)
            self.assertEqual(audio.call_count,2)
            self.assertEqual(strategist.call_args.kwargs['feedback']['reason'],'Visual action mismatch')
            self.assertEqual([a['status'] for a in self.entry['attempts']],['rejected','approved'])

    @patch('src.story_pipeline.quality.run_story')
    @patch('src.story_pipeline.storyboard_frames')
    @patch('src.story_pipeline.render_story')
    @patch('src.story_pipeline.audio.run_story')
    @patch('src.story_pipeline.video.run_story')
    @patch('src.story_pipeline.strategist.run_story')
    def test_two_rejections_never_create_approved_reel(self,strategist,video,audio,render,frames,qc):
        qc.side_effect=StoryRevision('Visual action mismatch')
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            with self.assertRaisesRegex(Veto,'No approved story after 2'):
                self.pipeline(out,strategist,video,audio,render,frames,qc)
            self.assertFalse((out/'reel.mp4').exists())
            self.assertEqual(len(self.entry['attempts']),2)
            self.assertEqual(render.call_count,2)

    @patch('src.story_pipeline.quality.run_story')
    @patch('src.story_pipeline.storyboard_frames')
    @patch('src.story_pipeline.render_story')
    @patch('src.story_pipeline.audio.run_story')
    @patch('src.story_pipeline.video.run_story')
    @patch('src.story_pipeline.strategist.run_story')
    def test_operational_api_error_never_regenerates(self,strategist,video,audio,render,frames,qc):
        qc.side_effect=Veto('HTTP 429')
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            with self.assertRaisesRegex(Veto,'HTTP 429'):
                self.pipeline(out,strategist,video,audio,render,frames,qc)
            self.assertFalse((out/'reel.mp4').exists())
            self.assertEqual(strategist.call_count,1)

    def test_climbing_rejected_before_voice(self):
        lines=copy.deepcopy(self.plan['lines'])
        lines[0]['text']='Can I climb up the tall tree?'
        with self.assertRaisesRegex(StoryRevision,'climb'):
            validate_lines(lines)

    def test_voice_budget_reserves_before_call(self):
        checkpoint=Mock()
        reserve_voice_render(self.ledger,self.entry,self.slot,True,checkpoint)
        self.assertEqual(self.entry['voice_render_attempts'],1)
        checkpoint.assert_called_once()
        reserve_voice_render(self.ledger,self.entry,self.slot,True,checkpoint)
        self.assertEqual(self.entry['voice_render_attempts'],2)
        with self.assertRaisesRegex(Veto,'Two rendered candidates'):
            reserve_voice_render(self.ledger,self.entry,self.slot,True,checkpoint)

    def test_daily_retry_budget(self):
        now=datetime.fromisoformat(self.slot.replace('Z','+00:00'))
        for i in range(1,9):
            key=(now-timedelta(hours=i)).strftime('%Y-%m-%dT%H:00Z')
            self.ledger['entries'][key]={'voice_render_attempts':2}
        self.entry['voice_render_attempts']=1
        with self.assertRaisesRegex(Veto,'daily free-tier voice budget'):
            reserve_voice_render(self.ledger,self.entry,self.slot,True,Mock())

    def test_contact_sheets_sample_inside_each_scene(self):
        timings=[{'start':i*4,'end':(i+1)*4,'sample':i*4+1.2} for i in range(3)]
        for timing in timings:
            t=review_sample_times(timing)
            self.assertEqual(len(t),3)
            self.assertLess(t[0],t[1])
            self.assertLess(t[1],t[2])
            self.assertTrue(all(timing['start']<=x<timing['end'] for x in t))
        def fake_extract(*args):
            Image.new('RGB',(432,768),(100,170,120)).save(args[-1])
        with tempfile.TemporaryDirectory() as d:
            with patch('src.story_render.execute',side_effect=fake_extract) as extract:
                paths=storyboard_frames(Path('fixture.mp4'),Path(d),timings)
                self.assertEqual(extract.call_count,9)
                self.assertEqual(len(paths),2)
                with Image.open(paths[0]) as im: self.assertEqual(im.size,(1320,814))
                with Image.open(paths[1]) as im: self.assertEqual(im.size,(722,2010))


if __name__=='__main__': unittest.main()
