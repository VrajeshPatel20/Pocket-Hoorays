from ..common import *

def run(model,plan,slot):
    if model.live:
        d=model.ask('Audio and Editing Director','Independently review the story and visual plan for clarity at phone size, 2 caption beats, gentle pacing, and emotional tone. Suggest a soundtrack mood warm, gentle, or bright. Do not copy commercial songs. If necessary revise the text without changing the core idea. Return {"decision":"approve or veto","hook":"final beat 1", "payoff":"final beat 2","mood":"warm, gentle or bright","rationale":"..."}',{'plan':plan},review=True)
        check_vote(d)
        if d.get('mood') not in MOODS: raise Veto('Unknown soundtrack mood.')
        return {**plan,'hook':validate_text(d.get('hook'),14,85),'payoff':validate_text(d.get('payoff'),14,85),'mood':d['mood']},opinion('Audio & Editing',d['rationale'],mode='model')
    return {**plan,'mood':rng(slot+'audio').choice(MOODS)},opinion('Audio & Editing','Selected an original chime soundtrack and two timed caption beats.',mode='offline preview')

from ..story import editing_agent as run_story
