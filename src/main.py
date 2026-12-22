from .common import *
from .model import AgentModel
from .agents import strategist,video,audio,quality,analyst,publisher
from .render import render,sample_frames
from .art import make_art
from .story import entry_data,story_preflight
from .story_render import render_story,storyboard_frames
import argparse, subprocess, sys
from datetime import timedelta

def persist(path,ledger,git_push):
    write_json(path,ledger)
    if git_push:
        try:
            subprocess.run(['git','add','--',str(path.relative_to(ROOT))],cwd=ROOT,check=True,capture_output=True)
            if subprocess.run(['git','diff','--cached','--quiet'],cwd=ROOT).returncode!=0:
                subprocess.run(['git','commit','-m','Record reel automation checkpoint'],cwd=ROOT,check=True,capture_output=True)
                subprocess.run(['git','push','origin','HEAD'],cwd=ROOT,check=True,capture_output=True,timeout=45)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            raise Veto('Ledger could not be pushed. Stop and reconcile before retry.') from None

def run(mode='preview',slot=None,offline=False,ledger_path=None,output_dir=None):
    if mode not in ('preview','publish'): raise Veto('Invalid operation.')
    live=mode=='publish'; slot=slot or slot_now()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:00Z',slot): raise Veto('Invalid slot.')
    if live and (not is_enabled('PUBLISH_ENABLED') or os.getenv('GITHUB_ACTIONS')!='true' or offline or slot!=slot_now()):
        raise Veto('Live requests require enabled GitHub Actions, current hour, and model review.')
    ledger_path=ledger_path or ROOT/'state/ledger.json'; ledger=read_json(ledger_path)
    if ledger.get('schema')!=1 or not isinstance(ledger.get('entries'),dict): raise Veto('Invalid ledger schema.')
    entries=ledger['entries']
    if live and any(e.get('status')=='publish_pending' for e in entries.values()):
        raise Veto('Uncertain previous publish. Inspect Instagram and reconcile the pending ledger entry before continuing.')
    if live and slot in entries: print('Already attempted this UTC hour. No duplicate post.'); return None
    if live:
        cutoff=utcnow()-timedelta(hours=24)
        if sum(e.get('status')=='published' and datetime.fromisoformat(e['published_at'])>=cutoff for e in entries.values())>=24:
            print('Daily cap reached; skip without catch-up.'); return None
    model=AgentModel(key='' if offline else None)
    if offline: model.key=''
    if live and not model.live: raise Veto('Live posting requires Groq API key for independent AI reviews.')
    out=output_dir or ROOT/'output'/slot.replace(':','')
    out.mkdir(parents=True,exist_ok=True)
    reviews=[]; entry={'slot':slot,'status':'started','reviews':reviews}
    def checkpoint():
        if live:
            entries[slot]=entry
            persist(ledger_path,ledger,True)
        else:
            write_json(out/'review.json',entry)
    def record(report):
        reviews.append(report)
        print(report['agent']+': '+report['decision']+' | '+report['rationale'])
    stage='Performance Analyst'
    try:
        ig=publisher.Instagram() if live else None
        if ig: ig.check()
        performance,report=analyst.run(ledger,ig,slot,model)
        record(report)
        content_format=os.getenv('CONTENT_FORMAT','story').strip().lower()
        if content_format not in ('story','quote'): raise Veto('Invalid content format.')
        if live and content_format!='story': raise Veto('Live account is configured for animated stories only.')
        if content_format=='story':
            stage='Content Strategist'
            script,report=strategist.run_story(model,slot,ledger,performance);record(report)
            stage='AI Video Generator'
            plan,report=video.run_story(model,script,slot);record(report)
            stage='Audio & Editing'
            plan,report=audio.run_story(model,plan,slot);record(report)
            entry.update(entry_data(plan))
            entry['art_source']='Original reusable animated puppet cast and stage'
            stage='Quality Control preflight';story_preflight(plan,ledger)
            stage='Video rendering'
            final,tech=render_story(plan,out,slot,live=live,model_voice=model.live)
            entry['technical']=tech
            stage='Quality Control'
            qc=quality.run_story(model,plan,ledger,tech,reviews,storyboard_frames(final,out,tech['scene_timing']));record(qc)
        else:
            stage='Content Strategist'
            script,report=strategist.run(model,slot,ledger,performance);record(report)
            stage='AI Video Generator'
            plan,report=video.run(model,script,ledger,slot);record(report)
            stage='Audio & Editing'
            plan,report=audio.run(model,plan,slot);record(report)
            entry.update(theme=plan['theme'],asset=plan['asset'],hook=plan['hook'],payoff=plan['payoff'],script_hash=digest(plan['hook'],plan['payoff']),caption=plan['caption'],motion=plan['motion'],mood=plan['mood'])
            stage='Quality Control preflight';quality.preflight(plan,ledger)
            stage='Video rendering'
            artwork,source=make_art(plan,out,offline=offline or not model.live)
            entry['art_source']=source
            entry['art_hash']=hashlib.sha256(artwork.read_bytes()).hexdigest()
            if source.startswith('fresh') and any(e.get('art_hash')==entry['art_hash'] for e in entries.values()):
                raise Veto('Fresh art exactly repeats earlier artwork.')
            final,tech=render(plan,out,slot,art=artwork)
            entry['technical']=tech
            stage='Quality Control'
            qc=quality.run(model,plan,ledger,tech,reviews,frames=sample_frames(final,out));record(qc)
        entry['status']='approved'
        (out/'caption.txt').write_text(publisher.caption(plan)+'\n')
        write_json(out/'review.json',entry)
        if live:
            stage='Automated Publisher'
            # Store final plan and all reviews before hosting or contacting publish.
            checkpoint()
            report=publisher.run(ig,publisher.GitHubTransport(),plan,qc,final,slot,entry,checkpoint)
            record(report)
            # Store the final logged publisher rationale; publishing receipt was already saved.
            checkpoint()
        else:
            record(opinion('Automated Publisher','Preview mode: no media uploaded, no Instagram call, no publishing.',decision='skip'))
            entry['status']='preview'
        write_json(out/'review.json',entry)
        return final
    except Veto as err:
        record(opinion(stage,str(err),decision='veto'))
        # Do not rewrite a pending receipt: ambiguity must remain visibly pending.
        if entry.get('status') not in ('publish_pending','published'): entry['status']='vetoed'
        entry['error']=str(err)[:500]
        write_json(out/'review.json',entry)
        if live: checkpoint()
        raise

def main():
    p=argparse.ArgumentParser(description='Independent six-agent reel studio')
    p.add_argument('--mode',choices=['preview','publish'],default='preview')
    p.add_argument('--offline',action='store_true',help='Use curated AI-made art and bank; local preview only')
    p.add_argument('--slot',help='Optional fixed UTC hour for repeatable preview')
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    try:
        result=run(a.mode,a.slot,a.offline,output_dir=a.output)
        if result: print('Reel complete: '+str(result))
    except Veto as e:
        print('STOPPED: '+str(e),file=sys.stderr); sys.exit(2)
if __name__=='__main__': main()
