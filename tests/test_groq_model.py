import tempfile
import base64, io
import unittest
from pathlib import Path
from PIL import Image
from unittest.mock import Mock, patch
from src.common import Veto
from src.model import AgentModel, provider_error, short_retry_after


class GroqRequests(unittest.TestCase):
    @staticmethod
    def success():
        response=Mock(ok=True)
        response.json.return_value={'choices':[{'message':{'content':'{"decision":"approve","score":90}'}}]}
        return response

    @patch('src.model.requests.post')
    def test_vision_request_matches_groq_multimodal_json_mode(self, post):
        post.return_value=self.success()
        model=AgentModel('test-only-key'); model.vision='qwen/qwen3.8-27b'
        with tempfile.TemporaryDirectory() as d:
            frames=[Path(d)/f'{i}.jpg' for i in range(3)]
            for p in frames: p.write_bytes(b'fixture')
            self.assertEqual(model.ask('QC','Inspect three frames',{'scene':'garden'}, review=True,images=frames)['score'],90)
        body=post.call_args.kwargs['json']
        self.assertEqual(body['model'],'qwen/qwen3.8-27b')
        self.assertEqual(body['reasoning_effort'],'none')
        self.assertEqual(body['response_format'],{'type':'json_object'})
        self.assertEqual([m['role'] for m in body['messages']],['user'])
        self.assertIn('Inspect three frames',body['messages'][0]['content'][0]['text'])
        self.assertEqual(len(body['messages'][0]['content']),4)

    @patch('src.model.requests.post')
    def test_text_reviewer_preserves_working_settings(self, post):
        post.return_value=self.success()
        AgentModel('test-only-key').ask('Text reviewer','Review story',{},review=True)
        body=post.call_args.kwargs['json']
        self.assertEqual(body['reasoning_effort'],'low')
        self.assertEqual([m['role'] for m in body['messages']],['system','user'])

    @patch('src.model.requests.post')
    def test_terms_error_diagnoses_without_raw_body(self, post):
        response=Mock(ok=False,status_code=400)
        response.json.return_value={'error':{'code':'model_terms_required','type':'invalid_request_error','message':'sensitive raw payload'}}
        post.return_value=response
        with self.assertRaises(Veto) as err:
            AgentModel('test-only-key').ask('QC','Review',{})
        self.assertIn('model_terms_required',str(err.exception))
        self.assertNotIn('sensitive',str(err.exception))

    def test_unrecognized_error_fields_are_not_logged(self):
        response=Mock(status_code=400)
        response.json.return_value={'error':{'code':'secret_example','param':'secret_example'}}
        self.assertEqual(provider_error(response),'HTTP 400')


class VisualQuotaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.images=[]
        for i,color in enumerate(((230,30,30),(10,60,210))):
            p=Path(self.tmp.name)/f'{i}.jpg'
            Image.new('RGB',(432,768),color).save(p,quality=95)
            self.images.append(p)
        self.model=AgentModel('test-only-key');self.model.vision='qwen/qwen3.8-27b'

    @staticmethod
    def failure(status,headers=None):
        res=Mock(ok=False,status_code=status,headers=headers or {})
        res.json.return_value={'error':{'code':'rate_limit_exceeded'}}
        return res

    def ask(self,payload=None):
        return self.model.ask('QC','Review two boards',payload or {'scene':'garden'},review=True,images=self.images)

    @patch('src.model.requests.post')
    def test_413_retries_same_evidence_as_one_image(self,post):
        post.side_effect=[self.failure(413),GroqRequests.success()]
        self.assertEqual(self.ask()['score'],90)
        self.assertEqual(post.call_count,2)
        first,second=[c.kwargs['json'] for c in post.call_args_list]
        self.assertEqual(len(first['messages'][0]['content']),3)
        self.assertEqual(len(second['messages'][0]['content']),2)
        self.assertEqual(first['messages'][0]['content'][0],second['messages'][0]['content'][0])
        self.assertLessEqual(second['max_completion_tokens'],400)
        data=second['messages'][0]['content'][1]['image_url']['url'].split(',',1)[1]
        with Image.open(io.BytesIO(base64.b64decode(data))) as im:
            a=im.getpixel((im.width//2,im.height//4))
            b=im.getpixel((im.width//2,3*im.height//4))
            self.assertGreater(a[0],a[2])
            self.assertGreater(b[2],b[0])

    @patch('src.model.requests.post')
    def test_persistent_413_fails_closed(self,post):
        post.side_effect=[self.failure(413),self.failure(413)]
        with self.assertRaisesRegex(Veto,'HTTP 413'):
            self.ask()
        self.assertEqual(post.call_count,2)

    @patch('src.model.requests.post')
    def test_large_prompt_consolidates_proactively(self,post):
        post.return_value=GroqRequests.success()
        self.ask({'description':'word '*800})
        self.assertEqual(len(post.call_args.kwargs['json']['messages'][0]['content']),2)

    @patch('src.model.time.sleep')
    @patch('src.model.requests.post')
    def test_short_429_waits_once(self,post,sleep):
        post.side_effect=[self.failure(429,{'retry-after':'3','x-ratelimit-remaining-requests':'10'}),GroqRequests.success()]
        self.assertEqual(self.ask()['score'],90)
        sleep.assert_called_once_with(3.25)
        self.assertEqual(post.call_count,2)

    @patch('src.model.time.sleep')
    @patch('src.model.requests.post')
    def test_daily_429_never_retries(self,post,sleep):
        post.return_value=self.failure(429,{'retry-after':'3','x-ratelimit-remaining-requests':'0'})
        with self.assertRaisesRegex(Veto,'HTTP 429'): self.ask()
        self.assertEqual(post.call_count,1)
        sleep.assert_not_called()

    @patch('src.model.requests.post')
    def test_401_does_not_retry(self,post):
        post.return_value=self.failure(401)
        with self.assertRaisesRegex(Veto,'HTTP 401'): self.ask()
        self.assertEqual(post.call_count,1)
