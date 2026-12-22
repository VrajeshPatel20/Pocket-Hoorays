"""Isolated model calls with fail-closed, credential-safe error reporting."""
import os, json, base64
import requests
from .common import Veto

# Only known machine-readable values may enter public Actions logs. Never log
# raw provider response bodies or headers, which may contain request details.
SAFE_ERROR_CODES = frozenset({
    'model_terms_required', 'model_not_found', 'model_decommissioned',
    'invalid_api_key', 'invalid_request_error', 'invalid_request',
    'invalid_value', 'unsupported_value', 'unsupported_parameter',
    'invalid_parameter', 'invalid_image', 'image_parse_error',
    'context_length_exceeded', 'json_validate_failed', 'failed_generation',
    'rate_limit_exceeded', 'model_permission_denied', 'permission_denied',
    'insufficient_quota', 'authentication_error', 'invalid_model',
})
SAFE_PARAMS = frozenset({'model', 'messages', 'response_format',
    'reasoning_effort', 'reasoning_format', 'max_completion_tokens',
    'temperature', 'voice', 'input'})


def provider_error(response):
    details = [f'HTTP {response.status_code}']
    try:
        err = response.json().get('error', {})
        for key, allowed in (('code', SAFE_ERROR_CODES), ('type', SAFE_ERROR_CODES),
                             ('param', SAFE_PARAMS)):
            value = err.get(key)
            if isinstance(value, str) and value in allowed:
                details.append(f'{key}={value}')
        if err.get('code') == 'model_terms_required':
            details.append('Open the selected model in Groq Playground and review its terms')
    except (ValueError, AttributeError, TypeError):
        pass
    return '; '.join(details)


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
        body=json.dumps(payload, ensure_ascii=False)
        request = {'model':self.reviewer if review else self.creative,
                   'messages':[{'role':'system','content':system},{'role':'user','content':body}],
                   'response_format':{'type':'json_object'},
                   'temperature':0.25 if review else 0.65,
                   'max_completion_tokens':900, 'reasoning_effort':'low'}
        if images:
            if len(images)>3: raise Veto('Visual review accepts at most three sampled frames.')
            # Groq's documented Qwen vision+JSON format uses a single multimodal
            # user message. Do not carry over GPT-OSS reasoning settings.
            content=[{'type':'text','text':system+'\n\nReview evidence (JSON):\n'+body}]
            for path in images:
                img_b64=base64.b64encode(path.read_bytes()).decode('ascii')
                content.append({'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+img_b64}})
            request.update(model=self.vision, messages=[{'role':'user','content':content}],
                           max_completion_tokens=600)
            request.pop('reasoning_effort', None)
            # Qwen's default is non-thinking; make the JSON-mode choice explicit.
            if self.vision == 'qwen/qwen3.8-27b':
                request['reasoning_effort']='none'
        try:
            res=requests.post('https://api.groq.com/openai/v1/chat/completions',
                              headers={'Authorization':f'Bearer {self.key}'},
                              json=request,timeout=45)
            if not res.ok: raise Veto(f'{role} model unavailable ({provider_error(res)}); fail closed.')
            data=json.loads(res.json()['choices'][0]['message']['content'])
            if not isinstance(data,dict): raise ValueError('not object')
            return data
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            raise Veto(f'{role} returned no usable decision; fail closed.') from None
