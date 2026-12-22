import unittest
from unittest.mock import Mock, patch
from pathlib import Path
from src.common import *
from src.model import AgentModel
from src.art import make_art
from src.agents import strategist,video,audio,quality,publisher,analyst

class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.ledger={'schema':1,'entries':{}}
        self.model=AgentModel();self.model.key=''
    def plan(self):
        p,_=strategist.run(self.model,'2026-12-22T18:00Z',self.ledger,{})
        p,_=video.run(self.model,p,self.ledger,'test')
        p,_=audio.run(self.model,p,'test')
        return p
    def test_offline_agent_handoffs(self):
        p=self.plan();quality.preflight(p,self.ledger)
        self.assertIn(p['asset'],ASSETS)
    def test_duplicate_is_vetoed(self):
        p=self.plan()
        self.ledger['entries']['old']={**p,'script_hash':digest(p['hook'],p['payoff'])}
        with self.assertRaises(Veto): quality.preflight(p,self.ledger)
    def test_invalid_asset_vetoed(self):
        p=self.plan();p['asset']='not-an-asset'
        with self.assertRaises(Veto): quality.preflight(p,self.ledger)
    def test_model_veto_is_hard(self):
        m=Mock(live=True);m.ask.return_value={'decision':'veto','rationale':'Poor visual fit'}
        with self.assertRaises(Veto): video.run(m,self.plan(),self.ledger,'test')
    def test_publisher_refuses_offline_approval(self):
        with self.assertRaises(Veto): publisher.run(Mock(),Mock(),self.plan(),{'decision':'approve','mode':'offline preview'},Path('x'),'slot',{},Mock())
    def test_durable_checkpoint_before_post(self):
        ig=Mock();ig.create.return_value='123';ig.publish.return_value='456'
        trans=Mock();trans.upload.return_value=(1,'https://github.com/example/asset')
        e={};seen=[]
        def checkpoint(): seen.append(e.copy())
        publisher.run(ig,trans,self.plan(),{'decision':'approve','mode':'model + deterministic checks'},Path('x'),'slot',e,checkpoint)
        self.assertEqual(seen[0]['status'],'publish_pending')
        self.assertEqual(seen[1]['status'],'published')
        self.assertEqual(seen[1]['media_id'],'456')
    def test_uncertain_publish_keeps_pending(self):
        ig=Mock();ig.create.return_value='123';ig.publish.side_effect=Veto('uncertain')
        trans=Mock();trans.upload.return_value=(1,'https://github.com/example/asset')
        e={}
        with self.assertRaises(Veto): publisher.run(ig,trans,self.plan(),{'decision':'approve','mode':'model + deterministic checks'},Path('x'),'slot',e,Mock())
        self.assertEqual(e['status'],'publish_pending')
    def test_vision_gate_needs_frames(self):
        m=Mock(live=True)
        tech={'width':1080,'height':1920,'video_codec':'h264','audio_codec':'aac','fps':'30/1','duration':10.0,'size_bytes':1000}
        with self.assertRaises(Veto): quality.run(m,self.plan(),self.ledger,tech,[])
        m.ask.assert_not_called()
    def test_vision_score_below_threshold_vetoes(self):
        m=Mock(live=True)
        m.ask.return_value={'decision':'approve','score':79,'rationale':'Borderline'}
        tech={'width':1080,'height':1920,'video_codec':'h264','audio_codec':'aac','fps':'30/1','duration':10.0,'size_bytes':1000}
        with self.assertRaises(Veto): quality.run(m,self.plan(),self.ledger,tech,[],[Path('frame1'),Path('frame2')])
    def test_valid_model_qc(self):
        m=Mock(live=True)
        m.ask.return_value={'decision':'approve','score':89,'rationale':'Warm and legible'}
        tech={'width':1080,'height':1920,'video_codec':'h264','audio_codec':'aac','fps':'30/1','duration':10.0,'size_bytes':1000}
        result=quality.run(m,self.plan(),self.ledger,tech,[],[Path('frame1'),Path('frame2')])
        self.assertEqual(result['score'],89)
        self.assertEqual(result['mode'],'model + deterministic checks')
    def test_required_fresh_art_no_credentials(self):
        with patch.dict(os.environ,{'CF_ACCOUNT_ID':'','CF_AI_TOKEN':'','FRESH_ART_REQUIRED':'true'}):
            with self.assertRaises(Veto): make_art(self.plan(),Path('unused'))
    def test_analyst_cold_start(self):
        p,r=analyst.run(self.ledger)
        self.assertEqual(p['posts_measured'],0)
        self.assertEqual(p['favored_themes'],[])
if __name__=='__main__': unittest.main()
