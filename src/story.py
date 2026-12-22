"""Structured storyboard contract for the six-agent animated show."""
from .common import *
from difflib import SequenceMatcher
import math
SPEAKERS=('berry','pea')
ACTION_CONTRACT={
    'attempt':'Small repeated vertical hops in place; no climbing, jumping over objects or interacting with anything.',
    'step':'Short sideways shuffle and tiny bobs within the character position, not walking across the scene.',
    'surprise':'Worried expression, slight startled bob and talking pose.',
    'reassure':'Gentle whole-body lean and nod while talking; no touching or hugging.',
    'celebrate':'Bigger vertical hops in place, happy reaction and sparkles; the other character can react.',
    'pause':'Gentle idle body sway and talking or listening pose.',
    'wave':'Whole-body greeting sway and lean only; no moving hands or arms.',
    'bounce':'Rhythmic vertical hops in place and body tilt, like a simple little dance.',
}
ACTIONS=tuple(ACTION_CONTRACT)
MOVEMENT_LIMITS=('Only the specified body hops, small shuffles, body tilt, expression changes and speech are visible. '
                 'The characters cannot climb, walk around objects, pick anything up, manipulate props, touch each other, or articulate limbs. '
                 'Stages are fixed backdrops. Write a conversational story involving greetings, nerves, silly in-place dancing, '
                 'practice hops, small wins and emotional reactions. Dialogue may describe feelings and intentions, but do not '
                 'promise or narrate unsupported visible actions. Choose the precise action matching each character.')
# Conservative creative contract. These action words trigger a new candidate
# before the voice service is called; never remove a line from the final reel.
UNSUPPORTED_ACTION=re.compile(
    r"\b(?:climb\w*|ladder\w*|jump(?:ing|ed|s)?\s+over|leap(?:ing|ed|s)?\s+over|"
    r"pick(?:ing|ed|s)?\s+up|grab\w*|grasp\w*|carry\w*|throw\w*|catch\w*|"
    r"hug\w*|high[ -]five\w*|handshake\w*|shake\s+hands|"
    r"wave\s+(?:my|your|his|her|their|our|a|the)\s+hand\w*|"
    r"build\w*|dig\w*|swim\w*|fly\w*|flying|"
    r"sit(?:ting|s)?\s+down|lie\s+down|run(?:ning|s)?\s+(?:away|across|around|to)|"
    r"eat(?:ing|s)?|drink(?:ing|s)?|cook\w*|bake\w*|paint\w*|draw(?:ing|s)?)\b",re.I)


class StoryRevision(Veto):
    """A rejected creative candidate may be regenerated, not published."""


def story_vote(result):
    try: check_vote(result)
    except Veto as error: raise StoryRevision(str(error)) from None


def story_text(text,max_words,max_chars):
    try: return validate_text(text,max_words,max_chars)
    except Veto as error: raise StoryRevision(str(error)) from None
SCENES=('garden','kitchen','woodland','balcony')
MIN_SCENE_SECONDS=4
MAX_SCENE_SECONDS=8
STORY_DURATION=3*MIN_SCENE_SECONDS
MAX_STORY_DURATION=3*MAX_SCENE_SECONDS
DIALOGUE_START=.35
DIALOGUE_TAIL=.45

def validate_lines(lines):
    if not isinstance(lines,list) or len(lines)!=3: raise StoryRevision('Exactly three dialogue beats required.')
    result=[]
    for beat in lines:
        if not isinstance(beat,dict) or beat.get('speaker') not in SPEAKERS or beat.get('action') not in ACTIONS:
            raise StoryRevision('Invalid character or unrenderable action.')
        text=story_text(beat.get('text'),11,75)
        bad=UNSUPPORTED_ACTION.search(text)
        if bad: raise StoryRevision('Dialogue implies unsupported visible action: '+bad.group(0)+'. Use body hops, shuffles or reactions instead.')
        result.append({'speaker':beat['speaker'],'text':text,'action':beat['action']})
    if {e['speaker'] for e in result}!=set(SPEAKERS): raise StoryRevision('Both characters must participate.')
    if result[-1]['action'] not in ('celebrate','bounce','reassure'): raise StoryRevision('Final scene lacks visible positive payoff.')
    if len(set(e['action'] for e in result))<2: raise StoryRevision('Story action is repetitive.')
    return result

def normalize_story(d):
    if not isinstance(d,dict) or d.get('theme') not in {t['name'] for t in THEMES} or d.get('scene') not in SCENES:
        raise StoryRevision('Unknown story theme or stage.')
    return {'theme':d['theme'],'scene':d['scene'],'caption':story_text(d.get('caption'),28,160),'lines':validate_lines(d.get('lines'))}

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
            raise StoryRevision('Story is a duplicate or near duplicate.')
    if plan.get('mood') not in MOODS: raise Veto('Invalid music mood.')
    for c in SPEAKERS:
        for pose in ('neutral','talk','worry','happy'):
            if not (ROOT/f'assets/sprites/{c}-{pose}.png').is_file(): raise Veto('Character pose bank is incomplete.')
    if not (ROOT/f'assets/stages/{plan["scene"]}.jpg').is_file(): raise Veto('Story environment missing.')

def creative_agent(model,slot,ledger,performance,feedback=None):
    recent=list(ledger['entries'].values())[-12:]
    if model.live:
        d=model.ask('Content Strategist','Create a funny, heartwarming animated micro-story, not a motivational quote. Use three dialogue beats of at most 11 words / 75 characters each, at least one line from each character. First line hooks instantly with a tiny relatable dilemma or funny promise. Second creates reaction, last gives a surprising sweet payoff. STRICT movement contract: follow the action definitions supplied in the payload. No climbing or other unsupported actions. If a previous candidate was rejected, write a different concept and address the reason. Choose one supported action per beat and scene. Write fresh dialogue, not famous quotes. End with celebrate, bounce, or reassure. Return {"theme":"one allowed theme","scene":"one allowed stage","caption":"short caption","lines":[{"speaker":"berry or pea","text":"...","action":"allowed action"}, ... exactly 3], "rationale":"why viewers will keep watching"}',{'themes':[t['name'] for t in THEMES],'scenes':SCENES,'actions':ACTION_CONTRACT,'movement_limits':MOVEMENT_LIMITS,'previous_rejection':feedback,'characters':{'berry':'optimistic, excitable strawberry','pea':'gentle, witty little sprout'},'recent':[e.get('story_text') or (e.get('hook','')+' '+e.get('payoff','')) for e in recent],'performance':performance})
        return normalize_story(d),opinion('Content Strategist',str(d.get('rationale','Original narrative produced.'))[:500],mode='model')
    bank=read_json(ROOT/'content/story_bank.json')
    candidate=rng(slot).choice(bank)
    return normalize_story(candidate),opinion('Content Strategist','Selected an original authored three-beat story for offline preview.',mode='offline preview')

def visual_agent(model,story,slot):
    if model.live:
        d=model.ask('AI Video Generator / Visual Director','Review the actual storyboard independently. Characters are original felt puppets with neutral, talking, worried and happy poses. Interpret each action literally using the supplied movement contract, not imagined limb or prop animation. Visual director can choose an allowed stage and revise only action labels, not dialogue. Story must visibly move, react and deliver positive payoff. Reject text that implies unsupported gestures/props or unrenderable action. Return {"decision":"approve or veto","scene":"allowed stage","actions":["one per beat"],"rationale":"..."}',{'story':story,'actions':ACTION_CONTRACT,'movement_limits':MOVEMENT_LIMITS,'scenes':SCENES},review=True)
        story_vote(d); acts=d.get('actions')
        if not isinstance(acts,list) or len(acts)!=3 or any(a not in ACTIONS for a in acts) or d.get('scene') not in SCENES: raise StoryRevision('Visual direction failed schema.')
        result={**story,'scene':d['scene'],'lines':validate_lines([{**b,'action':a} for b,a in zip(story['lines'],acts)])}
        return result,opinion('AI Video Generator',d['rationale'],mode='model')
    return story,opinion('AI Video Generator','Approved action choreography, changes between three pose beats.',mode='offline preview')

def editing_agent(model,story,slot):
    if model.live:
        d=model.ask('Audio and Editing Director','Independently judge the story: funny or emotionally engaging hook, natural dialogue, two distinct characters, punchy dialogue designed for a 4-second beat with adaptive room for longer natural delivery, and warm or amusing payoff. Make the line punchier if necessary (max 11 words, 75 characters); preserve original speakers and actions; do not add any visible actions outside the movement contract; choose music bright, warm, or gentle. Reject a static quote or dull script. Return {"decision":"approve or veto","dialogue":["line1","line2","line3"],"mood":"bright, warm or gentle","rationale":"..."}',{'story':story,'actions':ACTION_CONTRACT,'movement_limits':MOVEMENT_LIMITS},review=True)
        story_vote(d); lines=d.get('dialogue')
        if not isinstance(lines,list) or len(lines)!=3 or d.get('mood') not in MOODS: raise StoryRevision('Editing decision failed schema.')
        result={**story,'mood':d['mood'],'lines':validate_lines([{**b,'text':t} for b,t in zip(story['lines'],lines)])}
        return result,opinion('Audio & Editing',d['rationale'],mode='model')
    return {**story,'mood':'bright'},opinion('Audio & Editing','Selected upbeat original music, two voices, and short turn-taking dialogue.',mode='offline preview')

def quality_agent(model,plan,ledger,technical,upstream,frames):
    story_preflight(plan,ledger)
    if technical['width']!=1080 or technical['height']!=1920 or technical['video_codec']!='h264' or technical['audio_codec']!='aac' or technical['fps']!='30/1' or not STORY_DURATION-.3<=technical['duration']<=MAX_STORY_DURATION+.3 or not 0<technical['size_bytes']<20_000_000:
        raise Veto('Story failed technical video checks.')
    timings=technical.get('scene_timing')
    if not isinstance(timings,list) or len(timings)!=3: raise Veto('Missing measured scene timing.')
    previous=0.0
    for beat in timings:
        if not isinstance(beat,dict): raise Veto('Invalid measured scene timing.')
        values=[beat.get(k) for k in ('start','end','voice_start','voice_end','sample')]
        if any(type(v) not in (float,int) or not math.isfinite(v) for v in values):
            raise Veto('Invalid measured scene timing.')
        start,end,voice_start,voice_end,sample=values
        if (abs(start-previous)>.02 or not MIN_SCENE_SECONDS-.02<=end-start<=MAX_SCENE_SECONDS+.02
            or not start<=voice_start<voice_end<=end-.35 or not voice_start<=sample<=voice_end):
            raise Veto('Scene timing or spoken dialogue falls outside its scene.')
        previous=end
    if abs(previous-technical['duration'])>.3: raise Veto('Encoded duration differs from dialogue timeline.')
    if technical.get('character_motion_score',0)<0.7: raise Veto('Insufficient character movement.')
    if model.live:
        if len(frames)!=2: raise Veto('Full-scene caption board and movement evidence board are required.')
        # Only send the actions actually used and concise technical metadata.
        # Each Qwen image costs 2048 input tokens; keep the full prompt small.
        motion_contract={b['action']:ACTION_CONTRACT[b['action']] for b in plan['lines']}
        d=model.ask('Independent Quality-Control Reviewer',
                    'Review two labeled boards of nine encoded video samples (possibly combined into one image). '
                    'The full-scene board has one entire frame per scene; the movement board has two chronological cropped frames per scene, arranged in rows. '
                    'Both are review montages, not the actual video layout. Compare the left and right movement panels for real pose or position changes. '
                    'Assess captions, composition, character consistency, supported actions, story hook and positive payoff. '
                    'Use the exact action definitions; a grounded moment does not disprove a hop. Veto any important defect, bland or unsafe content. '
                    'Do not claim to see unsampled frames or hear audio. Return {"decision":"approve or veto","score":integer 0-100,"rationale":"one or two concise sentences"}; approve only >=80.',
                    {'dialogue':plan['lines'],'scene':plan['scene'],'caption':plan['caption'],
                     'actions':motion_contract,'duration':round(technical['duration'],2),
                     'measured_motion':technical['character_motion_score']},review=True,images=frames)
        story_vote(d)
        if type(d.get('score')) is not int or not 80<=d['score']<=100: raise StoryRevision('Story QC score below 80 or invalid: '+str(d.get('rationale',''))[:300])
        return opinion('Quality Control',d['rationale'],score=d['score'],mode='model + deterministic checks')
    return opinion('Quality Control','Checked video format, movement score, screenplay, and duplication; offline preview does not substitute model approval.',mode='offline preview',score=None)
