import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from src.common import Veto
from src.model import AgentModel, provider_error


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
