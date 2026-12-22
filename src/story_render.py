"""Original, pose-based puppet animation with timed dialogue.
Runs at standard CPU-only GitHub Actions scale; no metered video API.
"""
from .common import *
from .story import (MIN_SCENE_SECONDS, MAX_SCENE_SECONDS, DIALOGUE_START, DIALOGUE_TAIL, SPEAKERS, StoryRevision)
from .model import provider_error
from .render import execute, probe, font
from PIL import Image, ImageDraw, ImageFilter, ImageOps
import numpy as np
import math, wave, subprocess, requests, tempfile, unicodedata
W,H=720,1280
FPS=24
SR=44100
MAX_VOICE_SECONDS=MAX_SCENE_SECONDS-DIALOGUE_START-DIALOGUE_TAIL
MAX_SPEEDUP=1.20

def note(m): return 440*2**((m-69)/12)
def mix_at(a,when,sig,gain=1):
    i=int(when*SR); n=min(len(sig),len(a)-i)
    if n>0:a[i:i+n]+=gain*sig[:n]

def sound_music(plan,seed,timings):
    duration=timings[-1]['end']
    r=rng(seed+'music')
    g=np.random.default_rng(int(r.random()*1e9)); a=np.zeros(round(duration*SR),dtype=np.float64)
    bpm={'bright':124,'warm':112,'gentle':104}[plan['mood']]; beat=60/bpm
    trans=r.choice([0,2,5]); chords=[(60,64,67),(57,60,64),(53,57,60),(55,59,62)]
    for b in range(int(duration/beat)+1):
        t=b*beat; root=chords[(b//4)%4][0]+trans
        x=np.arange(int(.35*SR))/SR
        kick=np.sin(2*np.pi*(44*x+2.5*(1-np.exp(-x*75))))*np.exp(-x*16)
        mix_at(a,t,kick,.20 if b%2==0 else .12)
        mix_at(a,t,np.sin(2*np.pi*note(root-12)*x)*np.exp(-x*8),.13)
        for half in (0,.5):
            h=np.arange(int(.085*SR))/SR
            noise=np.diff(g.standard_normal(len(h)),prepend=0)
            mix_at(a,t+beat*half,noise*np.exp(-h*45),.018)
        if b%2:
            q=np.arange(int(.16*SR))/SR
            mix_at(a,t,g.standard_normal(len(q))*np.exp(-q*35),.055)
        for j,n in enumerate(chords[(b//4)%4]):
            q=np.arange(int(.30*SR))/SR
            freq=note(n+12+trans)
            pluck=(np.sin(2*np.pi*freq*q)+.27*np.sin(2*np.pi*freq*2*q))*np.minimum(1,q*95)*np.exp(-q*11)
            mix_at(a,t+beat*.5+j*.013,pluck,.055)
    melody=[72,76,79,76,74,72,71,69,72,74,76,79,77,76,74,72,76,79,81,79]
    for i in range(int(duration/(beat*.5))+1):
        n=melody[i%len(melody)]
        q=np.arange(int(.40*SR))/SR; f=note(n+trans)
        sig=(np.sin(2*np.pi*f*q)+.42*np.sin(2*np.pi*f*2.005*q))*np.minimum(1,q*60)*np.exp(-q*8)
        mix_at(a,i*beat*.5+.12,sig,.072)
    # Every action gets a synchronized light, original sound accent.
    for i,beat in enumerate(plan['lines']):
        t=timings[i]['start']+2.2
        if beat['action']=='celebrate':
            for j,n in enumerate((76,79,84)):
                q=np.arange(int(.5*SR))/SR
                mix_at(a,t+j*.09,np.sin(2*np.pi*note(n+trans)*q)*np.exp(-q*5)*np.minimum(1,q*100),.11)
        elif beat['action'] in ('attempt','bounce','step','surprise'):
            q=np.arange(int(.24*SR))/SR; f=180+900*q
            mix_at(a,t,np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-q*7),.09)
    a*=np.minimum(1,np.arange(len(a))/SR/.08)*np.minimum(1,(len(a)-np.arange(len(a)))/SR/.28)
    return a

def pcm(path):
    with wave.open(str(path),'rb') as w:
        if w.getnchannels()!=1 or w.getframerate()!=SR or w.getsampwidth()!=2: raise Veto('Invalid dialogue audio format.')
        return np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(float)/32768

def voice_line(beat,index,out,model_voice):
    raw=out/f'line-{index}-raw.wav'; converted=out/f'line-{index}.wav'
    text=beat['text']; key=os.getenv('GROQ_API_KEY','')
    if model_voice:
        if not key: raise Veto('Story requires an authorized Groq voice key.')
        try:
            r=requests.post('https://api.groq.com/openai/v1/audio/speech',headers={'Authorization':'Bearer '+key},json={'model':'canopylabs/orpheus-v1-english','voice':'hannah' if beat['speaker']=='berry' else 'troy','input':text,'response_format':'wav'},timeout=45)
            if not r.ok: raise Veto(f'Voice service unavailable ({provider_error(r)}); no silent fallback on live story.')
            raw.write_bytes(r.content)
        except requests.RequestException: raise Veto('Voice provider not reachable.') from None
    else:
        # Local, explicitly rough guide voice. No automated credential calls.
        txt=out/f'line-{index}.txt'; txt.write_text(text)
        execute('ffmpeg','-v','error','-y','-f','lavfi','-i',f'flite=textfile={txt.resolve()}:voice={"slt" if beat["speaker"]=="berry" else "rms"}',raw)
    execute('ffmpeg','-v','error','-y','-i',raw,'-ar',str(SR),'-ac','1','-c:a','pcm_s16le',converted)
    s=trim_edge_silence(pcm(converted)); dur=len(s)/SR
    if dur<=0.20: raise Veto(f'Speech too short in scene {index+1}.')
    if dur>MAX_VOICE_SECONDS:
        # Preserve a natural delivery. Stretch the scene first; only then allow
        # a small, pitch-preserving tempo increase for an unusually long line.
        rate=dur/(MAX_VOICE_SECONDS-.12)
        if rate>MAX_SPEEDUP:
            raise StoryRevision(f'Speech in scene {index+1} is {dur:.2f}s; exceeds safe dialogue timing even after extending the scene.')
        trimmed=out/f'line-{index}-trimmed.wav'
        write_pcm(trimmed,s)
        timed=out/f'line-{index}-timed.wav'
        execute('ffmpeg','-v','error','-y','-i',trimmed,'-af',f'atempo={rate:.4f}',timed)
        s=trim_edge_silence(pcm(timed))
    peak=float(np.max(np.abs(s))) if len(s) else 0
    if peak<.005: raise Veto(f'Voice audio is silent in scene {index+1}.')
    return s/max(.03,peak)*.37


def trim_edge_silence(s):
    # Only trim quiet leading/trailing edges, never pauses inside a sentence.
    # Keep 160/200 ms padding around coarse 20 ms voiced blocks.
    if not len(s): return s
    block=round(.02*SR)
    padded=np.pad(s,(0,(-len(s))%block))
    levels=np.max(np.abs(padded.reshape(-1,block)),axis=1)
    threshold=max(.0008,min(.004,float(np.max(levels))*.01))
    active=np.flatnonzero(levels>threshold)
    if not len(active): return s
    first=max(0,int(active[0])*block-round(.16*SR))
    last=min(len(s),(int(active[-1])+1)*block+round(.20*SR))
    return s[first:last]


def write_pcm(path,s):
    with wave.open(str(path),'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(SR)
        w.writeframes((np.clip(s,-1,1)*32767).astype('<i2').tobytes())


def scene_timeline(signals):
    """Frame-aligned scene boundaries from measured, untruncated dialogue."""
    if len(signals)!=3: raise Veto('Expected exactly three voice lines.')
    timings=[]; start_frame=0
    for i,signal in enumerate(signals):
        seconds=len(signal)/SR
        if not .20<seconds<=MAX_VOICE_SECONDS:
            raise StoryRevision(f'Dialogue in scene {i+1} cannot fit safely ({seconds:.2f}s).')
        frames=max(MIN_SCENE_SECONDS*FPS,math.ceil((DIALOGUE_START+seconds+DIALOGUE_TAIL)*FPS-1e-9))
        if frames>MAX_SCENE_SECONDS*FPS: raise Veto(f'Scene {i+1} exceeds the duration cap.')
        start=start_frame/FPS
        end=(start_frame+frames)/FPS
        voice_start=round((start+DIALOGUE_START)*SR)/SR
        voice_end=voice_start+seconds
        timings.append({'start':start,'end':end,'voice_start':voice_start,
                        'voice_end':voice_end,'sample':voice_start+seconds*.6})
        start_frame+=frames
    return timings


def make_sound(plan,seed,out,model_voice):
    # Generate all three lines first; actual durations drive the whole timeline.
    signals=[voice_line(line,i,out,model_voice) for i,line in enumerate(plan['lines'])]
    timings=scene_timeline(signals)
    a=sound_music(plan,seed,timings)
    for signal,timing in zip(signals,timings):
        idx=round(timing['voice_start']*SR); n=len(signal)
        if idx+n>len(a): raise Veto('Dialogue would be clipped by the audio mix.')
        a[idx:idx+n]*=.33
        a[idx:idx+n]+=signal
    a=np.tanh(a*1.35)*.86
    track=out/'story-mix.wav'
    write_pcm(track,a)
    return track,timings

def load_cast():
    cast={}
    for c in SPEAKERS:
        for pose in ('neutral','talk','worry','happy'):
            im=Image.open(ROOT/f'assets/sprites/{c}-{pose}.png').convert('RGBA')
            # Cropping transparent margins is a video-rendering layout operation.
            bounds=im.getchannel('A').point(lambda a:255 if a>75 else 0).getbbox()
            if not bounds: raise Veto('Empty character pose.')
            cast[c,pose]=im.crop(bounds)
    return cast

# Caption-safe area in the 720x1280 working canvas (scaled to 1080x1920).
CAPTION_BOUNDS=(60, 1007, W-60, 1180)
CAPTION_STROKE=2
MIN_CAPTION_FONT=28
MAX_CAPTION_FONT=44


def graphemeish(text):
    """Keep combining marks, variation selectors and joined emoji attached."""
    clusters=[]
    for ch in text:
        if clusters and (unicodedata.category(ch).startswith('M') or ch=='\u200d'
                         or clusters[-1].endswith('\u200d') or '\U0001f3fb'<=ch<='\U0001f3ff'):
            clusters[-1]+=ch
        else:
            clusters.append(ch)
    return clusters


def caption_layout(text,draw):
    """Fit the entire dialogue using measured bounding boxes, never truncation."""
    left,top,right,bottom=CAPTION_BOUNDS
    words=text.split()
    if not words: raise Veto('Empty dialogue caption.')

    def fits(line,f):
        x1,_,x2,_=draw.textbbox((W/2,0),line,font=f,anchor='mt',stroke_width=CAPTION_STROKE)
        return left<=x1 and x2<=right

    def wrap(f,allow_break=False):
        result=[]; line=''
        for word in words:
            if not fits(word,f):
                if not allow_break: return None
                # Last-resort line break inside an exceptional unbroken token:
                # preserve every original character, including punctuation.
                if line: result.append(line); line=''
                part=''
                for cluster in graphemeish(word):
                    if part and not fits(part+cluster,f):
                        result.append(part); part=''
                    if not fits(cluster,f): return None
                    part+=cluster
                line=part
                continue
            trial=(line+' '+word).strip()
            if not line or fits(trial,f): line=trial
            else: result.append(line); line=word
        if line: result.append(line)
        return result

    for allow_break in (False,True):
        for size in range(MAX_CAPTION_FONT,MIN_CAPTION_FONT-1,-1):
            f=font(size); lines=wrap(f,allow_break=allow_break)
            if not lines or len(lines)>4: continue
            step=math.ceil(size*1.18)
            # Use the true stroked ink bounds, not approximate character counts.
            layout=[(line,top+i*step+CAPTION_STROKE) for i,line in enumerate(lines)]
            boxes=[draw.textbbox((W/2,y),line,font=f,anchor='mt',stroke_width=CAPTION_STROKE)
                   for line,y in layout]
            if all(left<=x1 and top<=y1 and x2<=right and y2<=bottom for x1,y1,x2,y2 in boxes):
                if any(a[3]>b[1] for a,b in zip(boxes,boxes[1:])): continue
                return f,layout
    raise StoryRevision('Dialogue cannot fit the readable caption area at the minimum font size.')


def caption_layer(beat):
    im=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(im)
    for y in range(900,H):
        alpha=int(205*min(1,(y-900)/150))
        d.line((0,y,W,y),fill=(21,25,17,alpha))
    d.text((W/2,167),brand(),font=font(27),fill=(255,246,219,240),stroke_width=2,stroke_fill=(27,22,17,180),anchor='mm')
    d.text((W/2,978),beat['speaker'].upper(),font=font(23),fill=(255,206,95,255),stroke_width=1,stroke_fill=(40,38,25,235),anchor='mm')
    f,layout=caption_layout(beat['text'],d)
    for line,y in layout:
        d.text((W/2,y),line,font=f,fill=(255,251,238,255),stroke_width=CAPTION_STROKE,stroke_fill=(23,29,20,255),anchor='mt')
    return im

def character_state(c,beat,t,talking):
    speak=c==beat['speaker']; action=beat['action']; phase=2*math.pi*t
    motion=2*math.sin(phase/2)
    xoff=0; jump=0; tilt=1.4*math.sin(phase/2)
    pose='neutral'
    if speak:
        # Talking and expression poses change throughout spoken syllables.
        pose='talk' if talking and int(t*7)%2==0 else 'neutral'
        if action=='surprise': pose='worry' if not talking or int(t*5)%2 else 'talk';jump=max(0,math.sin(phase))*12
        elif action in ('attempt','bounce','celebrate'):
            jump=max(0,math.sin(phase*1.1))* (95 if action=='celebrate' else 54)
            if not talking and action=='celebrate': pose='happy'
            tilt=5*math.sin(phase)
        elif action=='step': xoff=22*math.sin(phase*.5);jump=max(0,math.sin(phase*1.4))*15
        elif action in ('wave','reassure'): tilt=4*math.sin(phase/2);xoff=13*math.sin(phase/2)
    else:
        if action=='surprise': pose='worry' if t>1.7 else 'neutral'
        if action=='celebrate' and t>1.4: pose='happy';jump=max(0,math.sin(phase+.9))*56
        if action=='bounce' and t>2.4: pose='happy';jump=max(0,math.sin(phase+.5))*35
        motion=3*math.sin(phase*.4)
    return pose,xoff,jump+motion,tilt

def scene_at(t,timings):
    return next((i for i,scene in enumerate(timings) if t<scene['end']),len(timings)-1)


def frame_at(plan,background,cast,captions,t,timings):
    i=scene_at(t,timings); beat=plan['lines'][i]; local=t-timings[i]['start']
    canvas=background.copy()
    # mild shot framing differences via cast size and distance; actual puppet animation is the main motion.
    for ci,c in enumerate(SPEAKERS):
        speaking=c==beat['speaker'] and timings[i]['voice_start']<=t<=timings[i]['voice_end']
        pose,dx,jump,tilt=character_state(c,beat,local,speaking)
        center=199 if c=='berry' else 511
        height=int((455 if c=='berry' else 420)*(1.01 if c==beat['speaker'] else .96))
        obj=cast[c,pose]
        target=(int(obj.width*height/obj.height),height)
        sprite=obj.resize(target,Image.Resampling.LANCZOS).rotate(tilt,Image.Resampling.BICUBIC,expand=True)
        baseline=922
        x=int(center+dx-sprite.width/2);y=int(baseline-jump-sprite.height)
        shadow=Image.new('RGBA',(W,H),(0,0,0,0)); dr=ImageDraw.Draw(shadow)
        sw=int(94*max(.6,1-max(0,jump)/200))
        dr.ellipse((int(center+dx-sw),baseline-17,int(center+dx+sw),baseline+17),fill=(25,33,18,100))
        canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(13)))
        canvas.alpha_composite(sprite,(x,y))
    if beat['action']=='celebrate' and local>1.6:
        d=ImageDraw.Draw(canvas)
        for k in range(9):
            a=local*3+k*2*math.pi/9; rad=115+12*math.sin(local*3+k)
            x=360+math.cos(a)*rad;y=610+math.sin(a)*rad
            sz=int(3+3*(.5+.5*math.sin(local*8+k)))
            d.line((x-sz,y,x+sz,y),fill=(255,233,138,230),width=2)
            d.line((x,y-sz,x,y+sz),fill=(255,233,138,230),width=2)
    # measure motion from the art area before applying captions.
    motion=np.asarray(canvas.crop((40,390,680,945)).resize((120,100)).convert('RGB'),dtype=np.int16)
    canvas.alpha_composite(captions[i])
    return canvas.convert('RGB'),motion

def render_story(plan,out,seed,live=False,model_voice=False):
    out.mkdir(parents=True,exist_ok=True)
    if live and (not model_voice or not is_enabled('VOICE_ENABLED')): raise Veto('Live talking stories require VOICE_ENABLED=true.')
    # Validate layout/assets before spending any voice provider quota.
    captions=[caption_layer(b) for b in plan['lines']]
    cast=load_cast()
    track,times=make_sound(plan,seed,out,model_voice)
    duration=times[-1]['end']
    background=ImageOps.fit(Image.open(ROOT/f'assets/stages/{plan["scene"]}.jpg').convert('RGBA'),(W,H),Image.Resampling.LANCZOS)
    temporary=out/'story-visual.mp4'
    cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-vf','scale=1080:1920:flags=lanczos,fps=30,format=yuv420p','-c:v','libx264','-threads','2','-preset','veryfast','-crf','22','-maxrate','5M','-bufsize','10M','-movflags','+faststart',str(temporary)]
    scores=[]; prev=None
    with tempfile.TemporaryFile() as errors:
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=errors)
        try:
            for n in range(round(duration*FPS)):
                frame,metric=frame_at(plan,background,cast,captions,n/FPS,times)
                proc.stdin.write(frame.tobytes())
                if n%6==0:
                    if prev is not None:scores.append(float(np.mean(np.abs(metric-prev))))
                    prev=metric
            proc.stdin.close()
            if proc.wait(timeout=120)!=0: raise Veto('Story video encoding failed.')
        except (BrokenPipeError,subprocess.TimeoutExpired):
            proc.kill();proc.wait();raise Veto('Story rendering interrupted.') from None
        finally:
            if proc.poll() is None: proc.kill();proc.wait()
    final=out/'reel.mp4'
    execute('ffmpeg','-v','error','-y','-i',temporary,'-i',track,'-map','0:v','-map','1:a','-c:v','copy','-af','loudnorm=I=-15:TP=-1.5:LRA=7','-ar','44100','-ac','2','-c:a','aac','-b:a','160k','-t',f'{duration:.6f}','-movflags','+faststart',final)
    technical={**probe(final),'character_motion_score':round(float(np.mean(scores)),2),'scene_timing':times,'voiceover':True,'voice_type':'Groq Orpheus' if model_voice else 'local guide speech'}
    return final,technical

def review_sample_times(timing):
    # Actual encoded frames: initial hop peak, recovery on the ground and
    # a later reaction or sparkle. All samples stay within the current beat.
    start=timing['start']; end=timing['end']
    return (start+.23,start+.73,min(end-.20,max(start+2.23,timing['sample'])))


def storyboard_frames(video,out,timings):
    """Nine actual encoded samples, packed into two token-efficient boards."""
    if len(timings)!=3: raise Veto('Three scene timings required.')
    panel_w,panel_h=432,768
    gutter=6; top=40; ink=(26,28,31)
    # Board 1: one full frame per scene, for composition and caption review.
    captions=Image.new('RGB',(3*panel_w+4*gutter,panel_h+top+gutter),ink)
    caption_draw=ImageDraw.Draw(captions)
    # Board 2: two close-up panels per scene, for motion evidence (not a
    # modified video). Crop only the empty top/bottom, not the characters.
    crop_top,crop_bottom=155,600
    crop_h=crop_bottom-crop_top; label_h=36
    motion=Image.new('RGB',(2*panel_w+3*gutter,3*(crop_h+label_h+gutter)+gutter),ink)
    motion_draw=ImageDraw.Draw(motion)
    for i,scene in enumerate(timings):
        for j,t in enumerate(review_sample_times(scene)):
            target=out/f'story-qc-{i+1}-{j+1}.jpg'
            execute('ffmpeg','-v','error','-y','-ss',f'{t:.4f}','-i',video,'-frames:v','1','-vf','scale=432:768','-q:v','3',target)
            with Image.open(target) as raw:
                img=raw.convert('RGB')
                if j==2:
                    x=gutter+i*(panel_w+gutter)
                    captions.paste(img,(x,top))
                    caption_draw.text((x+8,20),f'Scene {i+1} | {t:.2f}s',anchor='lm',font=font(17),fill='white')
                else:
                    x=gutter+j*(panel_w+gutter)
                    y=gutter+i*(crop_h+label_h+gutter)
                    motion.paste(img.crop((0,crop_top,panel_w,crop_bottom)),(x,y+label_h))
                    motion_draw.text((x+8,y+label_h/2),f'Scene {i+1} | {t:.2f}s',anchor='lm',font=font(17),fill='white')
    paths=[out/'story-qc-captions.jpg',out/'story-qc-motion.jpg']
    captions.save(paths[0],quality=88,optimize=True)
    motion.save(paths[1],quality=88,optimize=True)
    return paths
