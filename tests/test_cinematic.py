from pathlib import Path
from copy import deepcopy
from unittest import TestCase
from unittest.mock import Mock,patch
from PIL import Image
import numpy as np
from src.common import ROOT,read_json,Veto
from src.concepts import CONCEPTS
from src.story import normalize_story,story_preflight,editing_agent,editorial_scores,entry_data,script_quality_agent,creative_agent
from src.cinematic import props_at,camera_box,W,H
from src.story_render import dialogue_chunks
from src.main import run

class CinematicTests(TestCase):
    def setUp(self):
        self.bank=read_json(ROOT/'content/story_bank.json')
        self.plan={**normalize_story(self.bank[0]),'mood':'bright'}

    def test_all_six_concepts_produce_different_prop_states(self):
        self.assertEqual(len(CONCEPTS),6)
        for key in CONCEPTS:
            with self.subTest(concept=key):
                frames=[np.asarray(props_at(key,i,.81,2.4,'berry','seed'),dtype=np.int16) for i in range(3)]
                for a,b in zip(frames,frames[1:]):
                    self.assertGreater(np.mean(np.abs(a-b)),.25)
                self.assertGreater(np.count_nonzero(frames[-1][:,:,3]),500)

    def test_contract_blocks_nonmatching_visual_states(self):
        draft=deepcopy(self.plan); draft['lines'][0]['action']='battery_low'
        with self.assertRaisesRegex(Veto,'physical prop states'):
            normalize_story(draft)

    def test_camera_has_distinct_reverse_and_reveal(self):
        a=camera_box(0,2,4,'berry'); b=camera_box(1,2,4,'pea'); c=camera_box(2,3,4,'berry')
        self.assertEqual(len({a,b,c}),3)
        self.assertGreater(b[0],a[0])
        for box in (a,b,c):
            self.assertTrue(0<=box[0]<box[2]<=W and 0<=box[1]<box[3]<=H)

    def test_editorial_blocks_even_one_low_dimension(self):
        good={'scores':dict(hook=9,relatability=8,originality=9,punchline=8)}
        self.assertEqual(editorial_scores(good)['punchline'],8)
        good['scores']['punchline']=7
        with self.assertRaisesRegex(Veto,'Editorial gate'): editorial_scores(good)
        with self.assertRaises(Veto): editorial_scores({'scores':None})

    def test_weak_script_vetoed_before_render(self):
        model=Mock(live=True)
        model.ask.return_value={'decision':'approve','dialogue':[b['text'] for b in self.plan['lines']],
            'mood':'bright','rationale':'Fine','scores':dict(hook=9,relatability=9,originality=6,punchline=9)}
        with self.assertRaises(Veto): editing_agent(model,self.plan,'slot')

    def test_independent_critic_blocks_weak_edit(self):
        model=Mock(live=True)
        model.ask.return_value={'decision':'approve','rationale':'Too familiar','scores':dict(hook=8,relatability=9,originality=5,punchline=9)}
        with self.assertRaises(Veto): script_quality_agent(model,self.plan)
        model.ask.return_value['scores']['originality']=8
        report=script_quality_agent(model,self.plan)
        self.assertEqual(report['mode'],'independent model critique')

    @patch.dict('os.environ',{'PREVIEW_CONCEPT':'checklist'})
    def test_preview_selects_requested_concept(self):
        plan,_=creative_agent(Mock(live=False),'slot',{'entries':{}},{})
        self.assertEqual(plan['concept'],'checklist')

    def test_rotate_recent_visual_concepts(self):
        other={**entry_data(self.plan),'status':'published','story_text':'a radically unrelated story','script_hash':'other'}
        with self.assertRaisesRegex(Veto,'Rotate visual concepts'):
            story_preflight(self.plan,{'entries':{'old':other}})

    def test_phrase_captions_preserve_text(self):
        for story in self.bank:
            for line in story['lines']:
                self.assertEqual(' '.join(dialogue_chunks(line['text'])),line['text'])

    @patch.dict('os.environ',{'PUBLISH_ENABLED':'true','CREATIVE_APPROVED':'false','GITHUB_ACTIONS':'true'})
    def test_approval_switch_prevents_publishing(self):
        with self.assertRaisesRegex(Veto,'CREATIVE_APPROVED'):run('publish')

