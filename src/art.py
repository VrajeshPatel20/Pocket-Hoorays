"""Fresh generated artwork: Cloudflare Workers AI (optional on free plan).
No new image API calls in offline preview mode.
"""
from .common import *
from .agents.video import DESCRIPTIONS
import requests,base64,io
from PIL import Image

def make_art(plan,out,offline=False):
    token=os.getenv('CF_AI_TOKEN','');account=os.getenv('CF_ACCOUNT_ID','')
    if offline or not (token and account):
        if not offline and is_enabled('FRESH_ART_REQUIRED'): raise Veto('Fresh AI illustration required, but Cloudflare credentials missing.')
        return ROOT/ASSETS[plan['asset']], 'AI-created starter artwork'
    if not re.fullmatch(r'[a-fA-F0-9]{32}',account): raise Veto('Invalid Cloudflare account ID.')
    prompt=('Single cinematic original 3D needle-felt miniature animation still. '
        f'Scene concept: {DESCRIPTIONS.get(plan["asset"],plan["asset"])}. Theme: {plan["theme"].replace("_"," ")}. '
        f'Emotional story: {plan["hook"]} {plan["payoff"]} '
        'Depict fictional friendly anthropomorphic food, plants or weather, with kind expressive eyes, soft textured wool and clay, detailed cozy environment, '
        'natural film lighting, rich tactile details, heartwarming atmosphere, no people, no logos, no existing characters, no text, no lettering. '
        'Center all important characters within the middle 45 percent width, frame wide with lots of extra space above, below and around the characters for a center-cropped vertical reel.')
    try:
        r=requests.post(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell',headers={'Authorization':'Bearer '+token},json={'prompt':prompt,'steps':8},timeout=90)
        if not r.ok: raise Veto(f'Fresh artwork unavailable (HTTP {r.status_code}); no publishing.')
        obj=r.json(); val=obj.get('result',{}).get('image')
        if not isinstance(val,str): raise ValueError('No image data')
        data=base64.b64decode(val,validate=True)
        if len(data)>15_000_000: raise ValueError('Image too large')
        with Image.open(io.BytesIO(data)) as im:
            if min(im.size)<450: raise ValueError('Image too small')
            im.verify()
        out.mkdir(parents=True,exist_ok=True)
        target=out/'fresh-art.jpg'
        # The API may return JPEG or PNG; ffmpeg detects bytes and validates before rendering.
        target.write_bytes(data)
        return target,'fresh Cloudflare FLUX.1 illustration'
    except (requests.RequestException,ValueError,TypeError,KeyError,OSError):
        raise Veto('Fresh AI artwork failed validation; no publishing.') from None
