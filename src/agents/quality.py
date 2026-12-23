from ..common import *
from difflib import SequenceMatcher

def preflight(plan,ledger):
    for k in ('hook','payoff'): validate_text(plan[k],14,85)
    validate_text(plan['caption'],28,160)
    if plan['asset'] not in ASSETS or not (ROOT/ASSETS[plan['asset']]).is_file(): raise Veto('Approved artwork missing.')
    current=normalize(plan['hook']+' '+plan['payoff'])
    if len(current.split())<5: raise Veto('Insufficient script.')
    for e in ledger['entries'].values():
        if e.get('script_hash')==digest(plan['hook'],plan['payoff']): raise Veto('Duplicate script.')
        if e.get('hook') and e.get('payoff'):
            old=normalize(e['hook']+' '+e['payoff'])
            if SequenceMatcher(None,current,old).ratio()>=0.91: raise Veto('Near-duplicate script.')
    if plan['motion'] not in MOTIONS or plan['mood'] not in MOODS: raise Veto('Unapproved motion or sound mood.')

def run(model,plan,ledger,technical,upstream,frames=None):
    preflight(plan,ledger)
    if technical['width']!=1080 or technical['height']!=1920 or technical['video_codec']!='h264' or technical['audio_codec']!='aac' or technical['fps']!='30/1' or not 9.7<=technical['duration']<=10.3 or not 0<technical['size_bytes']<20_000_000:
        raise Veto('Rendered media did not meet technical specification.')
    if model.live:
        if not frames or len(frames)!=2: raise Veto('Two rendered frame samples are required for visual quality approval.')
        d=model.ask('Independent Quality-Control and Safety Reviewer','Be skeptical. Check these original script beats, caption, asset description, other agents’ opinions and technical result for sincere good vibes, non-repetition, consistency, readability, platform appropriateness, and misleading or unsafe claims. You can veto; never defer automatically to upstream agents. Examine the two actual sampled video frames for caption legibility, cropping, emotional fit, unwanted text, inconsistent or distorted visual details, and unsafe imagery. Do not claim to inspect unsampled frames. Return {"decision":"approve or veto","rationale":"...","score":integer 0-100}. Approve only if score >= 80.',{'plan':plan,'upstream':upstream,'technical':technical},review=True,images=frames)
        check_vote(d)
        if type(d.get('score')) is not int or not 80<=d['score']<=100: raise Veto('Quality score below 80 or invalid.')
        return opinion('Quality Control',d['rationale'],score=d['score'],mode='model + deterministic checks')
    return opinion('Quality Control','Format, length, repeat and asset gates passed. Semantic model review was not run.',mode='offline preview',score=None)

from ..story import quality_agent as run_story, script_quality_agent as review_script
