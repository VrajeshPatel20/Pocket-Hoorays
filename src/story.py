"""Structured storyboard contract for the six-agent animated show."""
from .common import *
from difflib import SequenceMatcher
SPEAKERS=('berry','pea')
ACTIONS=('attempt','step','surprise','reassure','celebrate','pause','wave','bounce')
SCENES=('garden','kitchen','woodland','balcony')
STORY_DURATION=12
DIALOGUE_START=.35

def validate_lines(lines):
    if not isinstance(lines,list) or len(lines)!=3: raise Veto('Exactly three dialogue beats required.')
    result=[]
    for beat in lines:
        if not isinstance(beat,dict) or beat.get('speaker') not in SPEAKERS or beat.get('action') not in ACTIONS:
            raise Veto('Invalid character or unrenderable action.')
        result.append({'speaker':beat['speaker'],'text':validate_text(beat.get('text'),11,75),'action':beat['action']})
    if {e['speaker'] for e in result}!=set(SPEAKERS): raise Veto('Both characters must participate.')
    if result[-1]['action'] not in ('celebrate','bounce','reassure'): raise Veto('Final scene lacks visible positive payoff.')
    if len(set(e['action'] for e in result))<2: raise Veto('Story action is repetitive.')
    return result

def normalize_story(d):
    if not isinstance(d,dict) or d.get('theme') not in {t['name'] for t in THEMES} or d.get('scene') not in SCENES:
        raise Veto('Unknown story theme or stage.')
    return {'theme':d['theme'],'scene':d['scene'],'caption':validate_text(d.get('caption'),28,160),'lines':validate_lines(d.get('lines'))}

def script_text(p): return ' '.join(b['text'] for b in p['lines'])
def entry_data(p):
    lines=p['lines']
    return {'format':'story','theme':p['theme'],'asset':p['scene'],'hook':lines[0]['text'],'payoff':' '.join(b['text'] for b in lines[1:]),'story_text':script_text(p),'script_hash':digest(script_text(p)), 'caption':p['caption'],'scene':p['scene'],'lines':lines,'mood':p['mood']}
def story_preflight(plan,ledger):
    normalize_story(plan)
    current=normalize(script_text(plan))
    for entry in ledger['entries'].values():
        prev=entry.get('story_text') or (entry.get('hook','')+' '+entry.get('payoff',''))
        if prev and (entry.get('script_hash')==digest(script_text(plan)) or SequenceMatcher(None,current,normalize(prev)).ratio()>=0.90):
            raise Veto('Story is a duplicate or near duplicate.')
    if plan.get('mood') not in MOODS: raise Veto('Invalid music mood.')
    for c in SPEAKERS:
        for pose in ('neutral','talk','worry','happy'):
            if not (ROOT/f'assets/sprites/{c}-{pose}.png').is_file(): raise Veto('Character pose bank is incomplete.')
    if not (ROOT/f'assets/stages/{plan["scene"]}.jpg').is_file(): raise Veto('Story environment missing.')

def creative_agent(model,slot,ledger,performance):
    recent=list(ledger['entries'].values())[-12:]
    if model.live:
        d=model.ask('Content Strategist','Create a funny, heartwarming animated micro-story, not a motivational quote. Use three dialogue beats of at most 11 words / 75 characters each, at least one line from each character. First line hooks instantly with a tiny relatable dilemma or funny promise. Second creates reaction, last gives a surprising sweet payoff. The animation supports only body jumps, steps, speaking poses, reactions, and waves; do not describe objects or specific actions the renderer cannot perform. Choose one supported action per beat and scene. Write fresh dialogue, not famous quotes. End with celebrate, bounce, or reassure. Return {"theme":"one allowed theme","scene":"one allowed stage","caption":"short caption","lines":[{"speaker":"berry or pea","text":"...","action":"allowed action"}, ... exactly 3], "rationale":"why viewers will keep watching"}',{'themes':[t['name'] for t in THEMES],'scenes':SCENES,'actions':ACTIONS,'characters':{'berry':'optimistic, excitable strawberry','pea':'gentle, witty little sprout'},'recent':[e.get('story_text') or (e.get('hook','')+' '+e.get('payoff','')) for e in recent],'performance':performance})
        return normalize_story(d),opinion('Content Strategist',str(d.get('rationale','Original narrative produced.'))[:500],mode='model')
    bank=read_json(ROOT/'content/story_bank.json')
    candidate=rng(slot).choice(bank)
    return normalize_story(candidate),opinion('Content Strategist','Selected an original authored three-beat story for offline preview.',mode='offline preview')

def visual_agent(model,story,slot):
    if model.live:
        d=model.ask('AI Video Generator / Visual Director','Review the actual storyboard independently. Characters are original felt puppets with neutral, talking, worried and happy poses. Visual director can choose an allowed stage and revise only action labels, not dialogue. Story must visibly move, react and deliver positive payoff. Reject text that implies unsupported gestures/props or unrenderable action. Return {"decision":"approve or veto","scene":"allowed stage","actions":["one per beat"],"rationale":"..."}',{'story':story,'actions':ACTIONS,'scenes':SCENES},review=True)
        check_vote(d); acts=d.get('actions')
        if not isinstance(acts,list) or len(acts)!=3 or any(a not in ACTIONS for a in acts) or d.get('scene') not in SCENES: raise Veto('Visual direction failed schema.')
        result={**story,'scene':d['scene'],'lines':validate_lines([{**b,'action':a} for b,a in zip(story['lines'],acts)])}
        return result,opinion('AI Video Generator',d['rationale'],mode='model')
    return story,opinion('AI Video Generator','Approved action choreography, changes between three pose beats.',mode='offline preview')

def editing_agent(model,story,slot):
    if model.live:
        d=model.ask('Audio and Editing Director','Independently judge the story: funny or emotionally engaging hook, natural dialogue, two distinct characters, clear timing in 4 seconds per beat, and warm or amusing payoff. Make the line punchier if necessary (max 11 words, 75 characters); preserve original speakers and actions; choose music bright, warm, or gentle. Reject a static quote or dull script. Return {"decision":"approve or veto","dialogue":["line1","line2","line3"],"mood":"bright, warm or gentle","rationale":"..."}',{'story':story},review=True)
        check_vote(d); lines=d.get('dialogue')
        if not isinstance(lines,list) or len(lines)!=3 or d.get('mood') not in MOODS: raise Veto('Editing decision failed schema.')
        result={**story,'mood':d['mood'],'lines':validate_lines([{**b,'text':t} for b,t in zip(story['lines'],lines)])}
        return result,opinion('Audio & Editing',d['rationale'],mode='model')
    return {**story,'mood':'bright'},opinion('Audio & Editing','Selected upbeat original music, two voices, and short turn-taking dialogue.',mode='offline preview')

def quality_agent(model,plan,ledger,technical,upstream,frames):
    story_preflight(plan,ledger)
    if technical['width']!=1080 or technical['height']!=1920 or technical['video_codec']!='h264' or technical['audio_codec']!='aac' or technical['fps']!='30/1' or not 11.7<=technical['duration']<=12.3 or not 0<technical['size_bytes']<20_000_000:
        raise Veto('Story failed technical video checks.')
    if technical.get('character_motion_score',0)<0.7: raise Veto('Insufficient character movement.')
    if model.live:
        if len(frames)!=3: raise Veto('Three scene samples required.')
        d=model.ask('Independent Quality-Control Reviewer','Evaluate all three sampled scene frames, dialogue, visual plan, and technical measurements. Critically inspect pose changes, legibility, composition, character consistency, action alignment, hook, narrative and positive payoff. Veto repetitive quote content, bland storytelling, obvious errors, or unsafe content. You cannot claim to inspect unsampled frames or hear audio. Return {"decision":"approve or veto","score":integer 0-100,"rationale":"..."}; approve only >=80.',{'story':plan,'technical':technical},review=True,images=frames)
        check_vote(d)
        if type(d.get('score')) is not int or not 80<=d['score']<=100: raise Veto('Story QC score below 80.')
        return opinion('Quality Control',d['rationale'],score=d['score'],mode='model + deterministic checks')
    return opinion('Quality Control','Checked video format, movement score, screenplay, and duplication; offline preview does not substitute model approval.',mode='offline preview',score=None)
