"""Bounded creative revision loop. Only independently approved candidates exit."""
from datetime import datetime, timedelta
from pathlib import Path
from .common import Veto, opinion, write_json
from .story import StoryRevision, entry_data, story_preflight
from .story_render import render_story, storyboard_frames
from .agents import strategist, video, audio, quality

MAX_CANDIDATES=3
MAX_RENDER_ATTEMPTS=2
# Three speech calls per rendered candidate. Reserve conservatively against
# the free-plan 100-request/day limit (normal hourly target is 72 calls).
MAX_DAILY_VOICE_RENDERS=32
MAX_DAILY_EXTRA_RENDERS=8


def reserve_voice_render(ledger,entry,slot,live,checkpoint):
    count=entry.get('voice_render_attempts',0)
    if count>=MAX_RENDER_ATTEMPTS:
        raise Veto('Two rendered candidates already attempted; stop without publishing.')
    if live:
        cutoff=datetime.fromisoformat(slot.replace('Z','+00:00'))-timedelta(hours=24)
        totals=[]
        for key,value in ledger['entries'].items():
            if key==slot: continue
            try: when=datetime.fromisoformat(key.replace('Z','+00:00'))
            except (ValueError,AttributeError): continue
            if when>cutoff:
                totals.append(value.get('voice_render_attempts',1 if value.get('status')=='published' else 0))
        totals.append(count)
        if sum(totals)>=MAX_DAILY_VOICE_RENDERS or (count>0 and sum(max(0,n-1) for n in totals)>=MAX_DAILY_EXTRA_RENDERS):
            raise Veto('Conservative daily free-tier voice budget reached; skip this candidate without publishing.')
    entry['voice_render_attempts']=count+1
    # Record before using the paid/metered service. No publishing action here.
    if live: checkpoint()


def build_reviewed_story(model,slot,ledger,performance,out,live,entry,record,checkpoint):
    feedback=None
    attempts=entry.setdefault('attempts',[])
    count=MAX_CANDIDATES if model.live else 1
    for number in range(1,count+1):
        folder=out/f'attempt-{number}'
        folder.mkdir(parents=True,exist_ok=True)
        audit={'attempt':number,'status':'started','opinions':[]}
        attempts.append(audit)
        stage='Content Strategist'
        final=None

        def report_opinion(report):
            value={**report,'attempt':number}
            audit['opinions'].append(value)
            record(value)

        try:
            script,report=strategist.run_story(model,slot,ledger,performance,feedback=feedback)
            audit['draft']=script
            report_opinion(report)
            stage='AI Video Generator'
            plan,report=video.run_story(model,script,slot)
            report_opinion(report)
            stage='Audio & Editing'
            plan,report=audio.run_story(model,plan,slot)
            report_opinion(report)
            audit['plan']=plan
            stage='Quality Control preflight'
            story_preflight(plan,ledger)
            report_opinion(quality.review_script(model,plan))
            stage='Video rendering'
            if model.live: reserve_voice_render(ledger,entry,slot,live,checkpoint)
            final,tech=render_story(plan,folder,slot+f':{number}',live=live,model_voice=model.live)
            audit['technical']=tech
            stage='Quality Control'
            sheets=storyboard_frames(final,folder,tech['scene_timing'])
            qc=quality.run_story(model,plan,ledger,tech,audit['opinions'],sheets)
            if qc.get('decision')!='approve':
                raise StoryRevision('Quality reviewer did not approve this candidate.')
            if model.live and qc.get('mode')!='model + deterministic checks':
                raise Veto('Missing independent model authorization.')
            report_opinion(qc)
            audit['status']='approved'
            entry.update(entry_data(plan))
            entry['art_source']='Cinematic v2 original felt cast, animated props and shot changes'
            entry['technical']=tech
            entry['approved_attempt']=number
            target=out/'reel.mp4'
            final.replace(target)
            return plan,qc,target
        except StoryRevision as err:
            # Never treat a veto as approval. Capture the reason and draft, then
            # regenerate through every role, rather than editing behind QC.
            audit.update(status='rejected',stage=stage,error=str(err)[:500])
            report_opinion(opinion(stage,str(err),decision='veto'))
            if final and final.exists(): final.replace(folder/'rejected-preview.mp4')
            write_json(out/'review.json',entry)
            feedback={'stage':stage,'reason':str(err)[:500],
                      'rejected_dialogue': [b['text'] for b in audit.get('plan',audit.get('draft',{})).get('lines',[])]}
            if number==count or (model.live and entry.get('voice_render_attempts',0)>=MAX_RENDER_ATTEMPTS):
                raise Veto(f'No approved story after {number} candidate(s): {err}') from None
            print(f'Candidate {number} rejected; requesting fresh concept and independent reviews.')
        except Veto as err:
            # Credentials, quotas, broken API, corrupt media and other
            # operational failures must not be retried as creative opinions.
            audit.update(status='failed',stage=stage,error=str(err)[:500])
            report_opinion(opinion(stage,str(err),decision='veto'))
            if final and final.exists(): final.replace(folder/'rejected-preview.mp4')
            write_json(out/'review.json',entry)
            raise
    raise Veto('No approved story; no publishing.')
