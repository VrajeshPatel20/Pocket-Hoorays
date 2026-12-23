"""Structured storyboard contract for the six-agent animated show."""
from .common import *
from difflib import SequenceMatcher
import math
SPEAKERS=('berry','pea')
from .concepts import CONCEPTS, ACTION_CONTRACT
ACTIONS=tuple(ACTION_CONTRACT)
MOVEMENT_LIMITS=('Original felt characters speak and react, with animated facial pose changes, body squash, tilts, and camera cuts. '
                 'Each concept has an actual animated prop transformation in all three scenes. The props are visual metaphors, not held. '
                 'No articulated fingers, walking, touching, climbing, or unseen people. Do not narrate other physical actions. '
                 'Write adult-relatable observational comedy, not a child-directed moral or motivational lecture.')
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
MIN_SCENE_SECONDS=3
MAX_SCENE_SECONDS=8
STORY_DURATION=3*MIN_SCENE_SECONDS
MAX_STORY_DURATION=3*MAX_SCENE_SECONDS
DIALOGUE_START=.16
DIALOGUE_TAIL=.45

def validate_lines(lines):
    if not isinstance(lines,list) or len(lines)!=3: raise StoryRevision('Exactly three dialogue beats required.')
    result=[]
    for beat in lines:
        if not isinstance(beat,dict) or beat.get('speaker') not in SPEAKERS or beat.get('action') not in ACTIONS:
            raise StoryRevision('Invalid character or unrenderable action.')
        text=story_text(beat.get('text'),11,75)
        if len(text.split())<3: raise StoryRevision('Dialogue must have at least three words.')
        bad=UNSUPPORTED_ACTION.search(text)
        if bad: raise StoryRevision('Dialogue implies unsupported visible action: '+bad.group(0)+'. Use body hops, shuffles or reactions instead.')
        result.append({'speaker':beat['speaker'],'text':text,'action':beat['action']})
    if {e['speaker'] for e in result}!=set(SPEAKERS) or result[0]['speaker']==result[1]['speaker'] or result[1]['speaker']==result[2]['speaker']: raise StoryRevision('Characters must alternate in three beats.')
    if result[-1]['action'] not in {c['actions'][-1] for c in CONCEPTS.values()}: raise StoryRevision('Final scene lacks visible positive payoff.')
    if len(set(e['action'] for e in result))<2: raise StoryRevision('Story action is repetitive.')
    return result

def normalize_story(d):
    if not isinstance(d,dict) or d.get('theme') not in {t['name'] for t in THEMES} or d.get('scene') not in SCENES:
        raise StoryRevision('Unknown story theme or stage.')
    concept=d.get('concept')
    if concept not in CONCEPTS: raise StoryRevision('A supported visual comedy concept is required.')
    lines=validate_lines(d.get('lines'))
    if [b['action'] for b in lines]!=CONCEPTS[concept]['actions']: raise StoryRevision('The three physical prop states must follow the selected concept in order.')
    if d['theme']!=CONCEPTS[concept]['theme']: raise StoryRevision('Theme must match the selected concept.')
    return {'concept':concept,'theme':d['theme'],'scene':d['scene'],'caption':story_text(d.get('caption'),28,160),'lines':lines}

def script_text(p): return ' '.join(b['text'] for b in p['lines'])
def entry_data(p):
    lines=p['lines']
    return {'format':'story','concept':p['concept'],'theme':p['theme'],'asset':p['scene'],'hook':lines[0]['text'],'payoff':' '.join(b['text'] for b in lines[1:]),'story_text':script_text(p),'script_hash':digest(script_text(p)), 'caption':p['caption'],'scene':p['scene'],'lines':lines,'mood':p['mood']}
def story_preflight(plan,ledger):
    normalize_story(plan)
    current=normalize(script_text(plan))
    recent=[e for e in ledger['entries'].values() if e.get('status') in ('published','approved','publish_pending')]
    if any(e.get('concept')==plan['concept'] for e in recent[-2:]): raise StoryRevision('Rotate visual concepts; this one appeared in the last two approved posts.')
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
    used=[e.get('concept') for e in recent if e.get('status') in ('published','approved','publish_pending')][-2:]
    available={k:v for k,v in CONCEPTS.items() if k not in used}
    preview=os.getenv('PREVIEW_CONCEPT','auto').strip()
    if preview!='auto':
        if preview not in CONCEPTS: raise Veto('Invalid preview concept.')
        if preview not in available: raise StoryRevision('Selected preview concept appeared in the last two posts; choose another or auto.')
        available={preview:CONCEPTS[preview]}
    if model.live:
        d=model.ask('Content Strategist',
            'Write a short observational comedy skit for adults who scroll Instagram: work stress, social battery, overthinking, tiny wins, friendship. '
            'A concrete funny hook in the FIRST spoken line, an unexpected reply, then a sharp affectionate punchline that recontextualizes the setup. '
            'No generic affirmations, lectures, garden critters, childish hopping dialogue, or empty encouragement. Use everyday vocabulary, contractions, subtext and humor. '
            'Choose one available concept; copy its action list in order, its theme, and an allowed stage. Match the actual visual beats. '
            'Exactly three lines, 3-10 words each, <=75 characters, speakers alternate. Never narrate props that are not included. '
            'If rejected, change the joke and address feedback. Return {"concept":"key","theme":"theme","scene":"stage","caption":"short natural caption","lines":[{"speaker":"berry or pea","text":"...","action":"exact required action"}, ...3],"rationale":"specific hook and punchline"}.',
            {'concepts':available,'stages':SCENES,'limits':MOVEMENT_LIMITS,'previous_rejection':feedback,
             'characters':{'berry':'dramatic, relatable, slightly chaotic','pea':'dry wit and gentle warmth'},
             'recent':[e.get('story_text','') for e in recent],'performance':performance})
        draft=normalize_story(d)
        if draft['concept'] not in available: raise StoryRevision('The strategist must select an available visual concept.')
        return draft,opinion('Content Strategist',str(d.get('rationale','Original narrative produced.'))[:500],mode='model')
    bank=[p for p in read_json(ROOT/'content/story_bank.json') if p['concept'] in available]
    candidate=rng(slot).choice(bank)
    return normalize_story(candidate),opinion('Content Strategist','Selected an authored relatable comedy with an actual prop transformation.',mode='offline preview')


def visual_agent(model,story,slot):
    if model.live:
        contract=CONCEPTS[story['concept']]
        d=model.ask('AI Video Generator / Visual Director',
            'Independently examine whether every spoken line makes sense with each exact animated prop state. No invisible characters, unmodeled physical actions, or implied props. '
            'Judge if this is visually entertaining even without audio, with first-frame surprise, alternating speaker close-ups and a wide payoff. '
            'You may change the stage only; all three action labels and dialogue must stay intact. Veto if the scene or joke is mismatched. '
            'Return {"decision":"approve or veto","scene":"allowed stage","rationale":"specific visual setup and payoff"}.',
            {'story':story,'contract':contract,'limits':MOVEMENT_LIMITS,'scenes':SCENES},review=True)
        story_vote(d)
        if d.get('scene') not in SCENES: raise StoryRevision('Visual direction failed schema.')
        return {**story,'scene':d['scene']},opinion('AI Video Generator',d['rationale'],mode='model')
    return story,opinion('AI Video Generator','Prop animation, speaker/reaction close-ups and wide reveal.',mode='offline preview')


EDITORIAL_DIMENSIONS=('hook','relatability','originality','punchline')

def editorial_scores(d):
    scores=d.get('scores')
    if not isinstance(scores,dict) or any(type(scores.get(k)) is not int or not 8<=scores[k]<=10 for k in EDITORIAL_DIMENSIONS):
        raise StoryRevision('Editorial gate: hook, relatability, originality and punchline must each score at least 8/10.')
    return {k:scores[k] for k in EDITORIAL_DIMENSIONS}


def editing_agent(model,story,slot):
    if model.live:
        d=model.ask('Audio and Editing Director',
            'Be a tough social-video comedy editor, not a cheerleader. Rewrite stiff lines into short natural speech (3-10 words, <=75 chars), preserve the speakers, prop states and concept. '
            'First line must immediately establish a relatable problem; second line must subvert it; last line needs an actual unexpected laugh or memorable emotional turn, NOT a lesson or generic motivational sentence. '
            'Veto if the script feels like preschool content, a greeting card, generic positivity or if any spoken event is absent in visuals. '
            'Independently score your FINAL script using four dimensions 0-10 and only approve if EVERY score is >=8. '
            'Return {"decision":"approve or veto","dialogue":["line1","line2","line3"],"mood":"bright, warm or gentle","scores":{"hook":8,"relatability":8,"originality":8,"punchline":8},"rationale":"why an adult would stop scrolling and stay to hear the punchline"}.',
            {'story':story,'contract':CONCEPTS[story['concept']]},review=True)
        story_vote(d); scores=editorial_scores(d); lines=d.get('dialogue')
        if not isinstance(lines,list) or len(lines)!=3 or d.get('mood') not in MOODS: raise StoryRevision('Editing decision failed schema.')
        result={**story,'mood':d['mood'],'lines':validate_lines([{**b,'text':t} for b,t in zip(story['lines'],lines)])}
        return result,opinion('Audio & Editing',d['rationale'],mode='model',scores=scores)
    return {**story,'mood':'bright'},opinion('Audio & Editing','Selected original rhythmic score, expressive dialogue, prop-synchronized effects and tight cuts.',mode='offline preview')

def script_quality_agent(model,story):
    """Independent blind read-through before spending speech and render quota."""
    if not model.live:
        return opinion('Quality Control preflight','Offline authored concept; live independent editorial judgement not run.',mode='offline preview')
    d=model.ask('Independent Comedy and Retention Critic',
        'Blind review: you did not write or edit this script. Imagine a busy adult seeing the opening while scrolling. '
        'Reject a generic positive message, forced joke, dialogue that sounds like children, or any line that narrates a prop or event that is not actually visible. '
        'Does the first line create curiosity? Is the middle reply a genuine turn, and is the last line a specific memorable surprise rather than an explanation? '
        'Give 0-10 independently for every dimension; approve only if each >=8. Be demanding; a merely cute reel is not good enough. '
        'Return {"decision":"approve or veto","scores":{"hook":8,"relatability":8,"originality":8,"punchline":8},"rationale":"specific strongest or weakest beat"}.',
        {'dialogue':story['lines'],'concept':CONCEPTS[story['concept']]},review=True)
    story_vote(d)
    return opinion('Quality Control preflight',d['rationale'],scores=editorial_scores(d),mode='independent model critique')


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
                    'The full-scene board has one complete frame per scene; the second board has two chronological complete frames per scene, arranged in rows. '
                    'Both are review montages, not the actual video layout. Compare the left and right movement panels for real pose or position changes. '
                    'Assess captions, composition, character consistency, supported actions, story hook and positive payoff. '
                    'Verify the prop transformation really occurs and the shot changes meaningfully; reject generic wholesome dialogue, stiff visuals, visual mismatch, or a weak punchline. Veto if not entertaining for grown audiences. '
                    'Do not claim to see unsampled frames or hear audio. Return {"decision":"approve or veto","score":integer 0-100,"scores":{"hook":8,"visual_change":8,"composition":8,"payoff":8},"rationale":"specific evidence"}; approve only >=85 and each dimension >=8/10.',
                    {'dialogue':plan['lines'],'scene':plan['scene'],'caption':plan['caption'],
                     'actions':motion_contract,'duration':round(technical['duration'],2),
                     'measured_motion':technical['character_motion_score']},review=True,images=frames)
        story_vote(d)
        if type(d.get('score')) is not int or not 85<=d['score']<=100: raise StoryRevision('Story QC score below 85 or invalid: '+str(d.get('rationale',''))[:300])
        scores=d.get('scores')
        if not isinstance(scores,dict) or any(type(scores.get(k)) is not int or not 8<=scores[k]<=10 for k in ('hook','visual_change','composition','payoff')):
            raise StoryRevision('Final visual review must independently rate hook, visible change, composition and payoff at least 8/10 each.')
        return opinion('Quality Control',d['rationale'],score=d['score'],scores=scores,mode='model + deterministic checks')
    return opinion('Quality Control','Checked video format, movement score, screenplay, and duplication; offline preview does not substitute model approval.',mode='offline preview',score=None)
