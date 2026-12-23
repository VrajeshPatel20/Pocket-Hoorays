"""Original, pose-based puppet animation with timed dialogue.
Runs at standard CPU-only GitHub Actions scale; no metered video API.
"""
from .common import *
from .story import (MIN_SCENE_SECONDS, MAX_SCENE_SECONDS, DIALOGUE_START, DIALOGUE_TAIL, SPEAKERS, StoryRevision)
from .model import provider_error
from .cinematic import props_at, camera_box, character_pose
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
    """An original pocket-funk groove: swing drums, bass, mallets and prop foley."""
    duration=timings[-1]['end']
    r=rng(seed+'groove'); g=np.random.default_rng(int(r.random()*1e9))
    track=np.zeros(round(duration*SR),dtype=float)
    bpm={'bright':118,'warm':108,'gentle':101}[plan['mood']]; beat=60/bpm
    trans=r.choice([0,2,3,5])
    chords=[(60,64,67,71),(57,60,64,67),(53,57,60,64),(55,59,62,65)]
    def tone(m,length,decay=7,kind='keys'):
        x=np.arange(round(length*SR))/SR; f=note(m+trans)
        if kind=='bass':
            sig=np.sin(2*np.pi*f*x)+.38*np.sin(4*np.pi*f*x)+.10*np.sin(6*np.pi*f*x)
        else:
            sig=np.sin(2*np.pi*f*x)+.23*np.sin(4*np.pi*f*x)+.11*np.sin(6.01*np.pi*f*x)
        return sig*np.minimum(1,x*120)*np.exp(-x*decay)
    for b in range(math.ceil(duration/beat)+1):
        t=b*beat; chord=chords[(b//4)%4]; root=chord[0]
        x=np.arange(round(.30*SR))/SR
        kick=np.sin(2*np.pi*(46*x+2.1*(1-np.exp(-x*75))))*np.exp(-x*17)
        if b%4 in (0,2): mix_at(track,t,kick,.35)
        if b%4==3: mix_at(track,t+beat*.57,kick,.16)
        if b%2:
            x=np.arange(round(.15*SR))/SR
            noise=g.standard_normal(len(x)); clap=(noise-np.roll(noise,1))*.42
            clap*=np.exp(-x*24)*(1+.45*np.sin(x*2*math.pi*45))
            mix_at(track,t,clap,.115)
        for k,offset in enumerate((0,.56)):
            x=np.arange(round(.085*SR))/SR; noise=g.standard_normal(len(x))
            mix_at(track,t+offset*beat,(noise-np.roll(noise,1))*np.exp(-x*55),.026 if k else .018)
        mix_at(track,t+(.04 if b%2 else 0),tone(root-24 if b%2==0 else chord[2]-24,.43,5,'bass'),.24)
        if b%2==0: mix_at(track,t+beat*.56,tone(root-12,.20,10,'bass'),.105)
        for j,n in enumerate(chord):
            mix_at(track,t+beat*.55+j*.009,tone(n,.42,7),.038)
        if b%4 in (0,2,3): mix_at(track,t+.03,tone(chord[(b//2)%len(chord)]+12,.30,8),.073)
    # Foley accents coincide with graphic prop changes, NOT with generic hops.
    for i,timing in enumerate(timings):
        start=timing['start']; length=timing['end']-start
        for off in ((.07,.24,.43) if i==0 else (.15,.38,.58) if i==1 else (.13,.27,.42)):
            x=np.arange(round(.21*SR))/SR; fall=240+410*np.exp(-x*18)
            effect=np.sin(2*np.pi*np.cumsum(fall)/SR)*np.exp(-x*15)
            mix_at(track,start+off*length,effect,.09 if i<2 else .13)
        if i==2:
            for j,n in enumerate((72,76,79,83)):
                mix_at(track,start+.18*length+j*.08,tone(n,.55,5),.12)
    track*=np.minimum(1,np.arange(len(track))/SR/.04)*np.minimum(1,(len(track)-np.arange(len(track)))/SR/.25)
    return track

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


def make_sound(plan,seed,out,model_voice,include_signals=False):
    # Generate all three lines first; actual durations drive the whole timeline.
    signals=[voice_line(line,i,out,model_voice) for i,line in enumerate(plan['lines'])]
    timings=scene_timeline(signals)
    a=sound_music(plan,seed,timings)
    for signal,timing in zip(signals,timings):
        idx=round(timing['voice_start']*SR); n=len(signal)
        if idx+n>len(a): raise Veto('Dialogue would be clipped by the audio mix.')
        lo=max(0,idx-round(.09*SR)); hi=min(len(a),idx+n+round(.16*SR))
        a[lo:idx]*=np.linspace(1,.26,idx-lo,endpoint=False)
        a[idx:idx+n]*=.26
        a[idx+n:hi]*=np.linspace(.26,1,hi-idx-n,endpoint=False)
        a[idx:idx+n]+=signal
    a=np.tanh(a*1.35)*.86
    track=out/'story-mix.wav'
    write_pcm(track,a)
    return (track,timings,signals) if include_signals else (track,timings)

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

def scene_at(t,timings):
    return next((i for i,scene in enumerate(timings) if t<scene['end']),len(timings)-1)


def dialogue_chunks(line):
    # Phrase captions keep the mobile layout readable; all words are preserved.
    words=line.split()
    if len(words)<=5: return [line]
    cut=(len(words)+1)//2
    return [' '.join(words[:cut]),' '.join(words[cut:])]

def cinematic_caption(beat,chunk):
    layer=Image.new('RGBA',(W,H)); d=ImageDraw.Draw(layer)
    # Reserve the bottom UI area. A feathered gradient gives high contrast
    # without the previous large dark rectangular panel.
    for y in range(905,1190):
        alpha=int(182*min(1,(y-905)/75)*min(1,(1190-y)/70))
        d.line((0,y,W,y),fill=(22,22,22,alpha))
    text=chunk
    f,layout=caption_layout(text,d)
    color=(255,247,228) if beat['speaker']=='berry' else (224,253,224)
    for line,y in layout:
        d.text((W/2,y-20),line,font=f,fill=color,stroke_width=3,stroke_fill=(25,24,28,255),anchor='mt')
    d.text((W/2,1139),brand(),font=font(19),fill=(252,248,235,215),stroke_width=1,stroke_fill=(36,35,31,220),anchor='mm')
    return layer

def frame_at(plan,background,cast,captions,t,timings,signals=None,cache=None,seed='cinematic'):
    i=scene_at(t,timings); timing=timings[i]; beat=plan['lines'][i]; local=t-timing['start']
    duration=timing['end']-timing['start']; u=local/duration
    canvas=background.copy()
    lead=beat['speaker']
    # Unfold the actual story prop, not an imaginary movement or talking pose.
    prop=props_at(plan['concept'],i,u,local,lead,seed)
    canvas.alpha_composite(prop)
    cache={} if cache is None else cache
    # Expressive pose and squash/stretch driven by actual speech amplitude.
    for c in (SPEAKERS if i==2 else (lead,)):
        speaking=c==lead and timing['voice_start']<=t<=timing['voice_end']
        amplitude=0
        if speaking and signals is not None:
            j=max(0,round((t-timing['voice_start'])*SR)); window=signals[i][max(0,j-550):j+550]
            if len(window): amplitude=float(np.max(np.abs(window)))
        pose,tilt,jump,scale=character_pose(i,local,duration,speaking,c==lead,amplitude)
        center=(185 if c=='berry' else 535) if i==2 else (306 if c=='berry' else 414)
        if i==2: center+=int((1 if c=='berry' else -1)*18*min(1,u*2))
        height=round(((479 if c=='berry' else 437) if i==2 else (534 if c=='berry' else 505))*scale/6)*6
        tilt=round(tilt/2)*2
        key=(c,pose,height,tilt)
        if key not in cache:
            obj=cast[c,pose]; target=(int(obj.width*height/obj.height),height)
            cache[key]=obj.resize(target,Image.Resampling.LANCZOS).rotate(tilt,Image.Resampling.BICUBIC,expand=True)
        sprite=cache[key]; baseline=925
        shadow=Image.new('RGBA',(W,65)); d=ImageDraw.Draw(shadow)
        sw=int(85*max(.64,1-max(0,jump)/150))
        d.ellipse((center-sw,15,center+sw,45),fill=(29,26,23,115))
        canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(10)),(0,baseline-29))
        canvas.alpha_composite(sprite,(int(center-sprite.width/2),int(baseline-jump-sprite.height)))
    # Measure true world motion before camera or text changes.
    metric=np.asarray(canvas.crop((28,230,692,945)).resize((120,100)).convert('RGB'),dtype=np.int16)
    # A real insert shot isolates the changing prop during the hook and turn.
    # Cut back to performance, then the shared wide payoff. Keep the camera
    # deliberately fixed for the insert so object movement remains legible.
    if (i==0 and local<.52) or (i==1 and .25<=u<=.63):
        backdrop=background.filter(ImageFilter.GaussianBlur(8))
        backdrop=Image.blend(backdrop,Image.new('RGBA',(W,H),(38,33,30,255)),.20)
        # 1.25x object insert, with the actual animated prop and no characters.
        prop=prop.resize((900,1600),Image.Resampling.BICUBIC)
        backdrop.alpha_composite(prop,(-90,178))
        canvas=backdrop
    else:
        canvas=canvas.crop(camera_box(i,local,duration,lead)).resize((W,H),Image.Resampling.BICUBIC)
    layers=captions[i]
    speech=max(.01,timing['voice_end']-timing['voice_start'])
    # Caption phrase changes in proportion to word/character timing; full speech
    # is preserved. This is scene-level timing, not phoneme-aligned subtitles.
    spoken=max(0,min(.999,(t-timing['voice_start'])/speech))
    index=min(len(layers)-1,int(spoken*len(layers)))
    canvas.alpha_composite(layers[index])
    return canvas.convert('RGB'),metric

def render_story(plan,out,seed,live=False,model_voice=False):
    out.mkdir(parents=True,exist_ok=True)
    if live and (not model_voice or not is_enabled('VOICE_ENABLED')): raise Veto('Live talking stories require VOICE_ENABLED=true.')
    # Validate layout/assets before spending any voice provider quota.
    captions=[[cinematic_caption(b,c) for c in dialogue_chunks(b['text'])] for b in plan['lines']]
    cast=load_cast()
    track,times,signals=make_sound(plan,seed,out,model_voice,include_signals=True)
    duration=times[-1]['end']
    background=ImageOps.fit(Image.open(ROOT/f'assets/stages/{plan["scene"]}.jpg').convert('RGBA'),(W,H),Image.Resampling.LANCZOS)
    temporary=out/'story-visual.mp4'
    cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-vf','scale=1080:1920:flags=lanczos,fps=30,format=yuv420p','-c:v','libx264','-threads','2','-preset','veryfast','-crf','22','-maxrate','5M','-bufsize','10M','-movflags','+faststart',str(temporary)]
    scores=[]; prev=None; cache={}
    with tempfile.TemporaryFile() as errors:
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=errors)
        try:
            for n in range(round(duration*FPS)):
                frame,metric=frame_at(plan,background,cast,captions,n/FPS,times,signals,cache,seed)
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
    technical={**probe(final),'character_motion_score':round(float(np.mean(scores)),2),'scene_timing':times,'voiceover':True,'voice_type':'Groq Orpheus' if model_voice else 'local guide speech','creative_version':'cinematic-v2','concept':plan['concept']}
    return final,technical

def review_sample_times(timing):
    # Actual encoded frames: early hook/prop, mid-beat turn and late payoff.
    # All samples stay within the current beat.
    start=timing['start']; end=timing['end']
    duration=end-start
    return (start+.10,start+duration*.53,end-.18)


def storyboard_frames(video,out,timings):
    """Nine actual encoded samples, packed into two token-efficient boards."""
    if len(timings)!=3: raise Veto('Three scene timings required.')
    panel_w,panel_h=432,768
    gutter=6; top=40; ink=(26,28,31)
    # Board 1: one full frame per scene, for composition and caption review.
    captions=Image.new('RGB',(3*panel_w+4*gutter,panel_h+top+gutter),ink)
    caption_draw=ImageDraw.Draw(captions)
    # Board 2: two complete temporal samples per scene. The prop, character
    # and caption must all remain visible in the actual encoded evidence.
    # Keep the whole frame, including both caption phrases and upper props.
    motion_w,motion_h=352,626; label_h=36
    motion=Image.new('RGB',(2*motion_w+3*gutter,3*(motion_h+label_h+gutter)+gutter),ink)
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
                    x=gutter+j*(motion_w+gutter)
                    y=gutter+i*(motion_h+label_h+gutter)
                    motion.paste(img.resize((motion_w,motion_h),Image.Resampling.LANCZOS),(x,y+label_h))
                    motion_draw.text((x+8,y+label_h/2),f'Scene {i+1} | {t:.2f}s',anchor='lm',font=font(17),fill='white')
    paths=[out/'story-qc-captions.jpg',out/'story-qc-motion.jpg']
    captions.save(paths[0],quality=88,optimize=True)
    motion.save(paths[1],quality=88,optimize=True)
    return paths
