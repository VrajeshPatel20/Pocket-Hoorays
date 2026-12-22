from ..common import *

def run(model,slot,ledger,performance):
    entries=list(ledger['entries'].values())
    recent=entries[-36:]
    avoid=list({e.get('theme','') for e in recent[-2:]})
    themes=[t for t in THEMES if t['name'] not in avoid] or THEMES
    r=rng(slot)
    favored=set(performance.get('favored_themes',[]))
    theme=r.choices(themes,weights=[1.65 if t['name'] in favored else 1 for t in themes],k=1)[0]
    used={e.get('script_hash') for e in entries}
    recent_assets={e.get('asset') for e in recent[-2:]}
    choices=[a for a in theme['assets'] if a not in recent_assets] or theme['assets']
    if model.live:
        d=model.ask('Content Strategist','Propose one new 2-beat uplifting micro-story inspired by the theme and the listed original felt characters. Use natural, specific language, a subtle emotional turn, no direct request for likes. Return {"hook":"...", "payoff":"...", "caption":"...", "asset":"one allowed ID", "rationale":"..."}; each beat <= 14 words, <= 85 characters, caption <= 28 words.',{'theme':theme['name'],'allowed_assets':choices,'recent_dialogue':[e.get('hook','')+' '+e.get('payoff','') for e in recent[-12:]],'performance':performance})
        if d.get('asset') not in choices: raise Veto('Unapproved artwork choice.')
        d['hook']=validate_text(d.get('hook'),14,85); d['payoff']=validate_text(d.get('payoff'),14,85)
        d['caption']=validate_text(d.get('caption'),28,160)
        if not str(d.get('rationale','')).strip(): raise Veto('No strategy rationale.')
        result={'theme':theme['name'],'hook':d['hook'],'payoff':d['payoff'],'caption':d['caption'],'asset':d['asset']}
        report=opinion('Content Strategist',d['rationale'],mode='model')
    else:
        combos=[(h,p) for h in theme['hooks'] for p in theme['payoffs'] if digest(h,p) not in used]
        if not combos: raise Veto('Curated story bank exhausted for theme.')
        h,p=r.choice(combos); result={'theme':theme['name'],'hook':h,'payoff':p,'caption':theme['caption'],'asset':r.choice(choices)}
        report=opinion('Content Strategist','Selected a unique pairing from the original AI-authored bank and rotated themes.',mode='offline preview')
    if digest(result['hook'],result['payoff']) in used: raise Veto('Exact repeat detected.')
    return result,report

from ..story import creative_agent as run_story
