from pathlib import Path
import json, hashlib, os, random, re
from datetime import datetime, timezone
ROOT = Path(__file__).resolve().parent.parent
THEMES = json.loads((ROOT/'content/themes.json').read_text())
ASSETS = json.loads((ROOT/'content/assets.json').read_text())
DURATION = 10
MOTIONS = ('push','pull','drift')
MOODS = ('warm','gentle','bright')
class Veto(RuntimeError): pass

def utcnow(): return datetime.now(timezone.utc)
def slot_now(): return utcnow().strftime('%Y-%m-%dT%H:00Z')
def read_json(path): return json.loads(path.read_text())
def write_json(path,data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
    tmp.replace(path)
def normalize(text): return ' '.join(re.findall(r"[a-z0-9]+",str(text).lower()))
def digest(*items): return hashlib.sha256('|'.join(normalize(i) for i in items).encode()).hexdigest()
def rng(seed): return random.Random(int(hashlib.sha256(seed.encode()).hexdigest()[:16],16))
def brand(): return os.environ.get('BRAND_NAME','Pocket Hoorays').strip()[:35] or 'Pocket Hoorays'
def opinion(role, text, decision='approve', **extra):
    return {'agent': role,'decision':decision,'rationale': str(text)[:500],**extra}
def is_enabled(name): return os.environ.get(name,'false').strip().lower()=='true'
def validate_text(text, max_words=15, max_chars=90):
    if not isinstance(text,str) or not text.strip() or len(text)>max_chars or len(text.split())>max_words or '\n' in text:
        raise Veto('Text failed length/readability gate.')
    if re.search(r'https?://|@|#|[<>]|\b(?:guaranteed to|cure depression|kill yourself|give up on life)\b',text,re.I):
        raise Veto('Text failed safety/format gate.')
    return text.strip()
def check_vote(result):
    if not isinstance(result,dict) or result.get('decision') not in {'approve','veto'} or not str(result.get('rationale','')).strip():
        raise Veto('Agent response is incomplete.')
    if result['decision']=='veto': raise Veto('Agent veto: '+str(result['rationale'])[:300])
