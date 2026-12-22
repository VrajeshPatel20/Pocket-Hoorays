"""Isolated model calls with fail-closed, credential-safe error reporting."""
import os, json, base64, io, math, time
from PIL import Image, ImageOps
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


VISION_MAX_COMPLETION=400
DEFAULT_FREE_TPM=8000
QWEN_IMAGE_TOKENS=2048


def single_review_image(images):
    """Pack existing evidence boards together without dropping any samples."""
    opened=[]
    try:
        for path in images:
            with Image.open(path) as source:
                opened.append(source.convert('RGB'))
        if len(opened)<2: raise Veto('Cannot consolidate a single review board.')
        width=max(im.width for im in opened)
        height=sum(im.height for im in opened)+8*(len(opened)+1)
        combined=Image.new('RGB',(width,height),(26,28,31))
        y=8
        for im in opened:
            combined.paste(im,((width-im.width)//2,y))
            y+=im.height+8
        # Bound actual image bytes as well as the billed image count.
        combined.thumbnail((2048,3000),Image.Resampling.LANCZOS)
        buffer=io.BytesIO(); combined.save(buffer,format='JPEG',quality=86,optimize=True)
        return buffer.getvalue()
    except (OSError,ValueError) as error:
        raise Veto('Could not consolidate visual review evidence.') from None


def image_content(data):
    return {'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(data).decode('ascii')}}


def short_retry_after(response):
    """Respect the provider's short Retry-After; never retry exhausted daily quota."""
    if response.status_code!=429: return None
    try:
        wait=float(response.headers.get('retry-after',''))
        remaining=response.headers.get('x-ratelimit-remaining-requests')
        if remaining is not None and int(remaining)<=0: return None
        if math.isfinite(wait) and 0<wait<=65: return wait+.25
    except (ValueError,TypeError,AttributeError): pass
    return None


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
        body=json.dumps(payload, ensure_ascii=False, separators=(',',':'))
        request = {'model':self.reviewer if review else self.creative,
                   'messages':[{'role':'system','content':system},{'role':'user','content':body}],
                   'response_format':{'type':'json_object'},
                   'temperature':0.25 if review else 0.65,
                   'max_completion_tokens':900, 'reasoning_effort':'low'}
        compact=False
        if images:
            if len(images)>3: raise Veto('Visual review accepts at most three evidence images.')
            # Prepare one user-only message. The story path normally uses
            # two boards, which is 4096 Qwen image tokens, not 6144.
            prompt=system+'\n\nReview evidence (JSON):\n'+body
            content=[{'type':'text','text':prompt}]
            estimated_upper=len(prompt.encode('utf-8'))+len(images)*QWEN_IMAGE_TOKENS+VISION_MAX_COMPLETION+256
            if self.vision=='qwen/qwen3.8-27b' and len(images)>1 and estimated_upper>DEFAULT_FREE_TPM:
                content.append(image_content(single_review_image(images)))
                compact=True
                print(f'{role}: consolidated all review evidence into one image before the request.')
            else:
                content.extend(image_content(path.read_bytes()) for path in images)
            request.update(model=self.vision,messages=[{'role':'user','content':content}],
                           max_completion_tokens=VISION_MAX_COMPLETION)
            request.pop('reasoning_effort',None)
            if self.vision=='qwen/qwen3.8-27b': request['reasoning_effort']='none'
        try:
            waited=False
            while True:
                res=requests.post('https://api.groq.com/openai/v1/chat/completions',
                                  headers={'Authorization':f'Bearer {self.key}'},json=request,timeout=45)
                if res.ok: break
                if res.status_code==413 and images and len(images)>1 and not compact:
                    # Retry the same evidence once with fewer billed images,
                    # never regenerate speech or approve without visual QC.
                    print(f'{role}: HTTP 413; retrying the same evidence in one image.')
                    request={**request,'messages':[{'role':'user','content':[content[0],image_content(single_review_image(images))]}]}
                    compact=True
                    continue
                delay=short_retry_after(res)
                if delay is not None and not waited:
                    print(f'{role}: honoring short Groq Retry-After ({delay:.1f}s).')
                    time.sleep(delay); waited=True
                    continue
                raise Veto(f'{role} model unavailable ({provider_error(res)}); fail closed.')
            data=json.loads(res.json()['choices'][0]['message']['content'])
            if not isinstance(data,dict): raise ValueError('not object')
            return data
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            raise Veto(f'{role} returned no usable decision; fail closed.') from None
