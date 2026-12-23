import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from src.common import ROOT, Veto, read_json
from src.story import normalize_story, quality_agent
from src.story_render import (SR, FPS, MAX_VOICE_SECONDS, scene_timeline,
                              scene_at, make_sound, pcm, trim_edge_silence)


def signal(seconds):
    return np.full(round(seconds*SR),.1,dtype=float)


class StoryTimingTests(unittest.TestCase):
    def setUp(self):
        self.plan={**normalize_story(read_json(ROOT/'content/story_bank.json')[2]),'mood':'bright'}

    def test_short_lines_tighten_reel_without_clipping(self):
        timeline=scene_timeline([signal(2.5),signal(3),signal(1.5)])
        self.assertLess(timeline[-1]['end'],12)
        self.assertGreaterEqual(timeline[-1]['end'],9)
        self.assertEqual(timeline[0]['start'],0)
        self.assertTrue(all(t['voice_end']<=t['end']-.44 for t in timeline))

    def test_longer_speech_extends_beat_without_clipping(self):
        sounds=[signal(5.6),signal(2.2),signal(6.4)]
        timeline=scene_timeline(sounds)
        self.assertGreater(timeline[0]['end'],6)
        self.assertGreater(timeline[-1]['end'],16)
        self.assertLessEqual(timeline[-1]['end'],24)
        for i,beat in enumerate(timeline):
            self.assertAlmostEqual(beat['voice_end']-beat['voice_start'],len(sounds[i])/SR)
            self.assertGreaterEqual(beat['end']-beat['voice_end'],.44)
            self.assertEqual(scene_at(beat['sample'],timeline),i)
            self.assertAlmostEqual(beat['end']*FPS,round(beat['end']*FPS))

    def test_overlong_lines_fail_instead_of_truncating(self):
        with self.assertRaisesRegex(Veto,'scene 2'):
            scene_timeline([signal(2),signal(MAX_VOICE_SECONDS+.5),signal(2)])

    def test_edge_silence_preserves_internal_pause(self):
        source=np.concatenate((np.zeros(SR),signal(1),np.zeros(SR),signal(1),np.zeros(SR)))
        trimmed=trim_edge_silence(source)
        self.assertGreaterEqual(len(trimmed),3*SR)
        self.assertLess(len(trimmed),4*SR)
        self.assertEqual(np.count_nonzero(trimmed),2*SR)

    @patch('src.story_render.voice_line')
    def test_audio_mix_is_full_timeline(self, voice):
        voice.side_effect=[signal(5.5),signal(3.1),signal(4.6)]
        with tempfile.TemporaryDirectory() as d:
            audio,timeline=make_sound(self.plan,'test-mix',Path(d),True)
            mixed=pcm(audio)
            self.assertEqual(len(mixed),round(timeline[-1]['end']*SR))
            for timing in timeline:
                self.assertGreater(np.max(np.abs(mixed[round(timing['voice_start']*SR):round(timing['voice_end']*SR)])),.01)

    def test_quality_gate_vetoes_clipped_dialogue(self):
        timing=scene_timeline([signal(2),signal(5.5),signal(2)])
        tech={'width':1080,'height':1920,'video_codec':'h264','audio_codec':'aac',
              'fps':'30/1','duration':timing[-1]['end'],'size_bytes':10000,
              'character_motion_score':3.0,'scene_timing':timing}
        self.assertEqual(quality_agent(Mock(live=False),self.plan,{'entries':{}},tech,[],[])['decision'],'approve')
        timing[1]['voice_end']=timing[1]['end']+.1
        with self.assertRaisesRegex(Veto,'spoken dialogue'):
            quality_agent(Mock(live=False),self.plan,{'entries':{}},tech,[],[])


if __name__=='__main__': unittest.main()
