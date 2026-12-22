from ..common import *
DESCRIPTIONS={'pear':'pear with lantern on garden path','mushroom':'mushroom holding a flower','cloud':'cloud at rainy window with tea','friends':'pumpkin and pea sharing umbrella','seed':'seed admiring a sprout','strawberry':'strawberry watering plant','lemon':'lemon sharing tea with blueberry','sprout':'sprout in pot with books and candle'}

def run(model,script,ledger,slot):
    theme=next(t for t in THEMES if t['name']==script['theme'])
    recent_assets={e.get('asset') for e in list(ledger['entries'].values())[-2:]}
    allowed=[a for a in theme['assets'] if a not in recent_assets] or theme['assets']
    if model.live:
        d=model.ask('Visual Director','Independently critique the proposed script for visual coherence and audience retention. Select an allowed original image character that best communicates it. Recommend motion push, pull or drift. Approve only if the emotional progression works as a 10 second cinematic short; otherwise veto. Return {"decision":"approve or veto","asset":"allowed ID","motion":"push, pull or drift","rationale":"..."}',{'script':script,'allowed_artwork':{a:DESCRIPTIONS.get(a,a) for a in allowed}},review=True)
        check_vote(d)
        if d.get('asset') not in allowed or d.get('motion') not in MOTIONS: raise Veto('Invalid visual direction.')
        return {**script,'asset':d['asset'],'motion':d['motion']},opinion('AI Video Generator',d['rationale'],mode='model')
    return {**script,'motion':rng(slot+'motion').choice(MOTIONS)},opinion('AI Video Generator','Matched story to approved artwork and selected a cinematic camera motion.',mode='offline preview')

from ..story import visual_agent as run_story
