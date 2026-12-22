"""Generate a 10-second original story from an AI-generated illustration.
FFmpeg produces the video, while Pillow renders a transparent text overlay.
"""
from .common import *
from PIL import Image, ImageDraw, ImageFont
import subprocess, wave, math, struct, requests
FONT_CANDIDATES=['/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf','/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf','/System/Library/Fonts/Supplemental/Arial Bold.ttf']
W,H=1080,1920
def font(size):
    for f in FONT_CANDIDATES:
        if Path(f).exists(): return ImageFont.truetype(f,size)
    raise Veto('Missing caption font.')
def execute(*cmd):
    try:
        p=subprocess.run([str(x) for x in cmd],capture_output=True,timeout=240,check=True)
        return p.stdout
    except (subprocess.TimeoutExpired,subprocess.CalledProcessError,FileNotFoundError) as e:
        raise Veto('Media render or probe failed: '+str(getattr(e,'stderr',b'') or b'')[-450:]) from None
def wrap(draw,text,f,width):
    lines=[]; line=''
    for word in text.split():
        cand=(line+' '+word).strip()
        if line and draw.textlength(cand,font=f)>width: lines.append(line); line=word
        else: line=cand
    if line: lines.append(line)
    return lines
def overlay(text,path):
    image=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(image)
    # An unobtrusive gradient provides contrast, inside common Reel UI safe zones.
    for y in range(1050,1760):
        alpha=int(165*min(1,max(0,(y-1050)/380))*min(1,max(0,(1760-y)/150)))
        d.line((0,y,W,y),fill=(10,20,16,alpha),width=1)
    for size in (64,60,56,52,48):
        f=font(size); lines=wrap(d,text,f,790)
        if len(lines)<=3: break
    if len(lines)>3: raise Veto('Caption does not fit safe zone.')
    lineheight=size+15; y=1460-(len(lines)*lineheight)//2
    for line in lines:
        d.text((510,y),line,font=f,fill=(255,250,235,255),stroke_width=2,stroke_fill=(23,31,25,225),anchor='mt')
        y+=lineheight
    d.text((510,1620),brand(),font=font(27),fill=(255,248,224,215),anchor='mm',stroke_width=1,stroke_fill=(30,35,25,180))
    image.save(path)

def music(path,mood,seed):
    """Fresh gentle synthesized bells and pad using no licensed recordings."""
    sr=44100; r=rng(seed); root=r.choice([48,50,53,55,57]); step=[0,4,7,12,7,4,9,7] if mood=='bright' else [0,7,12,4,7,12,9,4]
    length=DURATION*sr; buf=bytearray()
    notes=[(0.38+i*1.12,440*2**((root+n-69)/12)) for i,n in enumerate(step)]
    pad_freqs=[440*2**((root+n-69)/12) for n in (0,7,12)]
    for i in range(length):
        t=i/sr; s=0
        for start,f in notes:
            x=t-start
            if 0<=x<2.5:
                env=min(1,x*27)*math.exp(-x*1.9)
                s+=0.11*env*(math.sin(2*math.pi*f*x)+.16*math.sin(2*math.pi*f*2.01*x))
        for f in pad_freqs: s+=.022*math.sin(2*math.pi*f*t)
        s*=min(1,t/.25,(DURATION-t)/.7)
        buf.extend(struct.pack('<h',int(max(-1,min(1,s))*32767)))
    with wave.open(str(path),'wb') as w: w.setnchannels(1);w.setsampwidth(2);w.setframerate(sr);w.writeframes(buf)

def probe(path):
    data=json.loads(execute('ffprobe','-v','error','-show_format','-show_streams','-of','json',path))
    v=next(s for s in data['streams'] if s['codec_type']=='video'); a=next((s for s in data['streams'] if s['codec_type']=='audio'),{})
    return {'width':v['width'],'height':v['height'],'video_codec':v['codec_name'],'audio_codec':a.get('codec_name'),'duration':float(data['format']['duration']),'size_bytes':path.stat().st_size,'fps':v['r_frame_rate'],'pixel_format':v.get('pix_fmt')}

def optional_voice(plan,out,track):
    if not is_enabled('VOICE_ENABLED'): return track,False
    key=os.getenv('GROQ_API_KEY','')
    if not key: return track,False
    voices=[]
    for index,text in enumerate((plan['hook'],plan['payoff'])):
        try:
            r=requests.post('https://api.groq.com/openai/v1/audio/speech',headers={'Authorization':'Bearer '+key},json={'model':'canopylabs/orpheus-v1-english','voice':'hannah','input':text,'response_format':'wav'},timeout=45)
            if not r.ok: raise Veto('Voice synthesis unavailable.')
            path=out/f'voice{index+1}.wav';path.write_bytes(r.content)
            with wave.open(str(path),'rb') as w: duration=w.getnframes()/w.getframerate()
            limit=4.1 if index==0 else 5.0
            if duration<=0 or duration/limit>1.3: raise Veto('Narration too long.')
            voices.append((path,max(1,duration/limit)))
        except (requests.RequestException,Veto,OSError,wave.Error,EOFError):
            print('Optional voice unavailable; using original instrumental soundtrack.')
            return track,False
    mixed=out/'mixed.wav'
    try:
        filters=f'[0:a]volume=0.30[m];[1:a]atempo={voices[0][1]:.4f},adelay=200|200[v1];[2:a]atempo={voices[1][1]:.4f},adelay=4650|4650[v2];[m][v1][v2]amix=inputs=3:duration=first:normalize=0,alimiter=limit=0.85[a]'
        execute('ffmpeg','-v','error','-y','-i',track,'-i',voices[0][0],'-i',voices[1][0],'-filter_complex',filters,'-map','[a]','-t','10',mixed)
        return mixed,True
    except Veto:
        print('Voice mix unavailable; using original instrumental soundtrack.')
        return track,False

def sample_frames(video,out):
    frames=[]
    for i,t in enumerate((2,7)):
        path=out/f'qc-frame-{i+1}.jpg'
        execute('ffmpeg','-v','error','-y','-ss',str(t),'-i',video,'-frames:v','1','-vf','scale=432:768','-q:v','3',path)
        frames.append(path)
    return frames

def render(plan,out,seed,art=None):
    out.mkdir(parents=True,exist_ok=True)
    art=art or ROOT/ASSETS[plan['asset']]
    p1,p2,track=out/'caption1.png',out/'caption2.png',out/'music.wav'
    overlay(plan['hook'],p1); overlay(plan['payoff'],p2); music(track,plan['mood'],seed)
    track,voice=optional_voice(plan,out,track)
    zoom={'push':'1.01+on*0.00029','pull':'1.10-on*0.00027','drift':'1.075'}[plan['motion']]
    x='iw/2-iw/zoom/2'+('+on*0.06' if plan['motion']=='drift' else '')
    # normalize photo to 9:16 and use oversampling before zoompan for smooth motion.
    filters=f"[0:v]scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,zoompan=z='{zoom}':x='{x}':y='ih/2-ih/zoom/2':d=300:s=1080x1920:fps=30,setsar=1[bg];[bg][1:v]overlay=0:0:enable='lt(t,4.5)'[v1];[v1][2:v]overlay=0:0:enable='gte(t,4.5)',format=yuv420p[v]"
    final=out/'reel.mp4'
    execute('ffmpeg','-hide_banner','-loglevel','error','-y','-threads','2','-i',art,'-i',p1,'-i',p2,'-i',track,'-filter_complex_threads','2','-filter_complex',filters,'-map','[v]','-map','3:a','-c:v','libx264','-pix_fmt','yuv420p','-color_range','tv','-preset','veryfast','-crf','22','-maxrate','5M','-bufsize','10M','-threads','2','-c:a','aac','-b:a','128k','-ar','44100','-ac','2','-t','10','-movflags','+faststart',final)
    return final,{**probe(final),'voiceover':voice}
