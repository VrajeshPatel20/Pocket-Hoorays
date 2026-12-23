import copy
import unittest
from unittest.mock import Mock
from src.story import normalize_story, story_preflight, quality_agent, entry_data
from src.common import ROOT, read_json, Veto


class StoryTests(unittest.TestCase):
    def setUp(self):
        self.plan = {**normalize_story(read_json(ROOT / 'content/story_bank.json')[2]), 'mood': 'bright'}
        self.ledger = {'entries': {}}
        self.tech = {'width':1080, 'height':1920, 'video_codec':'h264', 'audio_codec':'aac',
                     'fps':'30/1', 'duration':12., 'size_bytes':2_000_000, 'character_motion_score':4.0,
                     'scene_timing':[{'start':i*4,'end':(i+1)*4,'voice_start':i*4+.35,
                                      'voice_end':i*4+3.1,'sample':i*4+1.8} for i in range(3)]}
    def test_authored_bank(self):
        for candidate in read_json(ROOT / 'content/story_bank.json'):
            story_preflight({**normalize_story(candidate), 'mood':'bright'}, self.ledger)
    def test_both_characters_required(self):
        draft = copy.deepcopy(self.plan)
        for b in draft['lines']: b['speaker'] = 'berry'
        with self.assertRaises(Veto): normalize_story(draft)
    def test_unsupported_choreography(self):
        draft = copy.deepcopy(self.plan)
        draft['lines'][0]['action'] = 'fly'
        with self.assertRaises(Veto): normalize_story(draft)
    def test_duplicate_story(self):
        self.ledger['entries']['earlier'] = entry_data(self.plan)
        with self.assertRaises(Veto): story_preflight(self.plan, self.ledger)
    def test_motion_gate(self):
        model = Mock(live=False)
        with self.assertRaises(Veto):
            quality_agent(model, self.plan, self.ledger, {**self.tech, 'character_motion_score':0.1}, [], [])
    def test_vision_gate_and_threshold(self):
        model = Mock(live=True)
        with self.assertRaises(Veto): quality_agent(model,self.plan,self.ledger,self.tech,[],[])
        model.ask.return_value = {'decision':'approve','score':79,'rationale':'Not enough quality yet.'}
        with self.assertRaises(Veto): quality_agent(model,self.plan,self.ledger,self.tech,[],[1,2])
        model.ask.return_value = {'decision':'approve','score':88,'scores':{'hook':8,'visual_change':8,'composition':9,'payoff':8},'rationale':'Clear narrative and visible action.'}
        report=quality_agent(model,self.plan,self.ledger,self.tech,[],[1,2])
        self.assertEqual(report['score'],88)
        self.assertEqual(model.ask.call_args.kwargs['images'],[1,2])
        model.ask.return_value['scores']['payoff']=7
        with self.assertRaisesRegex(Veto,'Final visual review'):
            quality_agent(model,self.plan,self.ledger,self.tech,[],[1,2])


if __name__ == '__main__': unittest.main()
