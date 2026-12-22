"""One isolated model request per agent; no tools or secret data are given to models."""
import os, json, base64
import requests
from .common import Veto
class AgentModel:
    def __init__(self,key=None):
        self.key = key or os.getenv('GROQ_API_KEY','')
        self.creative = os.getenv('GROQ_CREATIVE_MODEL','openai/gpt-oss-20b')
        self.vision = os.getenv('GROQ_VISION_MODEL','qwen/qwen3.8-27b')
        self.reviewer = os.getenv('GROQ_REVIEW_MODEL','openai/gpt-oss-120b')
    @property
    def live(self): return bool(self.key)
    def ask(self, role, instruction, payload, review=False, images=None):
        if not self.key: raise Veto('A Groq key is required for model-agent execution.')
        system = f'You are the independent {role} in a wholesome animated reels studio. {instruction} Return ONLY a valid JSON object, no markdown. Avoid copied lines, famous quotes, brands, unsafe advice, medical claims, politics, harassment, manipulative engagement bait, and promises of guaranteed outcomes. Your output is advisory and cannot publish content.'
        body=json.dumps(payload,ensure_ascii=False)
        content=body
        if images:
            content=[{'type':'text','text':body}]
            for path in images:
                img_b64=base64.b64encode(path.read_bytes()).decode('ascii')
                content.append({'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+img_b64}})
        try:
            res=requests.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':f'Bearer {self.key}'},json={'model':self.vision if images else (self.reviewer if review else self.creative),'messages':[{'role':'system','content':system},{'role':'user','content':content}],'response_format':{'type':'json_object'},'temperature':0.65 if not review else 0.25,'max_completion_tokens':600 if images else 900,'reasoning_effort':'low'},timeout=45)
            if not res.ok: raise Veto(f'{role} model unavailable (HTTP {res.status_code}); fail closed.')
            data=json.loads(res.json()['choices'][0]['message']['content'])
            if not isinstance(data,dict): raise ValueError('not object')
            return data
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            raise Veto(f'{role} returned no usable decision; fail closed.') from None
