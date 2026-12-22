import random
import unittest
from PIL import Image, ImageDraw
from src.common import ROOT, read_json
from src.story import validate_lines
from src.story_render import (W,H,CAPTION_BOUNDS,CAPTION_STROKE,MIN_CAPTION_FONT,
                              caption_layout,caption_layer)


class CaptionLayoutTests(unittest.TestCase):
    def setUp(self):
        self.draw=ImageDraw.Draw(Image.new('RGBA',(W,H)))

    def assert_caption_fits(self,text):
        font,layout=caption_layout(text,self.draw)
        self.assertGreaterEqual(font.size,MIN_CAPTION_FONT)
        self.assertLessEqual(len(layout),4)
        self.assertEqual(''.join(''.join(line.split()) for line,_ in layout),''.join(text.split()))
        left,top,right,bottom=CAPTION_BOUNDS
        previous=None
        for line,y in layout:
            x1,y1,x2,y2=self.draw.textbbox((W/2,y),line,font=font,anchor='mt',stroke_width=CAPTION_STROKE)
            self.assertGreaterEqual(x1,left)
            self.assertLessEqual(x2,right)
            self.assertGreaterEqual(y1,top)
            self.assertLessEqual(y2,bottom)
            if previous is not None: self.assertGreaterEqual(y1,previous)
            previous=y2
        return font,layout

    def test_authored_story_bank(self):
        for story in read_json(ROOT/'content/story_bank.json'):
            for beat in story['lines']:
                self.assert_caption_fits(beat['text'])

    def test_long_allowed_dialogue(self):
        text="Sometimes tiny wins feel like the biggest victories in the whole world!"
        self.assertLessEqual(len(text),75)
        f,layout=self.assert_caption_fits(text)
        self.assertTrue(f.size<44 or len(layout)<=3)
        image=caption_layer({'speaker':'berry','text':text})
        self.assertEqual(image.size,(W,H))

    def test_wide_letters_and_unbroken_token(self):
        for text in ('W'*75,' '.join(['WWWWWW']*10), 'WOW! '*14+'WOW!', 'M'*74+'!'):
            self.assert_caption_fits(text)

    def test_long_caption_stress(self):
        rng=random.Random(20261222)
        alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'!?.,"
        for i in range(120):
            words=[]
            for _ in range(rng.randint(4,11)):
                word=''.join(rng.choice(alphabet) for _ in range(rng.randint(1,15)))
                if len(' '.join(words+[word]))>75: break
                words.append(word)
            text=' '.join(words)
            self.assert_caption_fits(text)


if __name__=='__main__': unittest.main()
