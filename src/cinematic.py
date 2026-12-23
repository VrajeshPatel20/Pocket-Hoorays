"""CPU-only miniature comedy stage: physical props, cuts and expressive acting.

The props are intentionally stylized graphic metaphors. Every visible state is
deterministic and reviewable; no promise of unimplemented limb animation.
"""
import math
from PIL import Image, ImageDraw, ImageFilter
from .render import font
from .common import rng

W,H=720,1280
INK=(39,42,49)
CREAM=(255,246,223)
GOLD=(252,195,87)
MINT=(116,203,163)
CORAL=(242,124,114)
BLUE=(119,178,222)

def ease(u):
    u=max(0,min(1,u))
    return u*u*(3-2*u)

def lerp(a,b,t): return a+(b-a)*t

def pop(u):
    u=max(0,min(1,u)); return 1+(u-1)**3+1.5*(u-1)**2*u

def star(d,x,y,r,color=GOLD):
    pts=[]
    for j in range(10):
        a=j*math.pi/5-math.pi/2; rr=r if j%2==0 else r*.42
        pts.append((x+math.cos(a)*rr,y+math.sin(a)*rr))
    d.polygon(pts,fill=color)

def text(d,xy,s,size,color=INK,anchor='mm'):
    d.text(xy,s,font=font(size),fill=color,anchor=anchor)

def card(im,x,y,w,h,col=CREAM,r=18,outline=(255,250,229)):
    d=ImageDraw.Draw(im)
    box=(int(x-w/2),int(y-h/2),int(x+w/2),int(y+h/2))
    d.rounded_rectangle((box[0]+6,box[1]+9,box[2]+6,box[3]+9),radius=r,fill=(46,31,24,115))
    d.rounded_rectangle(box,radius=r,fill=col,outline=outline,width=3)
    return box

def check(d,x,y,sz=14,col=(23,121,90)):
    d.line([(x-sz*.6,y),(x-sz*.1,y+sz*.53),(x+sz*.8,y-sz*.65)],fill=col,width=max(3,int(sz*.35)),joint='curve')

def tab(im,x,y,w,h,color,kind='web'):
    # Scale the complete browser card, including its contents. Details must
    # remain inside the card even during the closing/pop-in animation.
    if w<3 or h<3: return
    tile=Image.new('RGBA',(220,140))
    box=card(tile,104,63,194,114,color,14)
    d=ImageDraw.Draw(tile)
    d.line((box[0]+4,box[1]+23,box[2]-4,box[1]+23),fill=INK,width=2)
    for j,c in enumerate((CORAL,GOLD,MINT)):
        d.ellipse((box[0]+11+j*14,box[1]+8,box[0]+18+j*14,box[1]+15),fill=c)
    if kind=='music':
        cx,cy=104,74
        d.line((cx-6,cy+13,cx-6,cy-14,cx+19,cy-20,cx+19,cy+6),fill=INK,width=5,joint='curve')
        for a,b in ((cx-13,cy+15),(cx+12,cy+8)):
            d.ellipse((a-8,b-6,a+8,b+6),fill=INK)
    else:
        for j,frac in enumerate((.70,.43,.57)):
            d.rounded_rectangle((box[0]+13,box[1]+35+j*19,box[0]+13+194*frac,box[1]+43+j*19),radius=4,fill=(67,76,86,115))
    scaled=tile.resize((max(1,int(w*220/194)),max(1,int(h*140/114))),Image.Resampling.LANCZOS)
    im.alpha_composite(scaled,(int(x-scaled.width/2),int(y-scaled.height/2)))

def confetti(im,seed,u,center=(360,482),count=24):
    d=ImageDraw.Draw(im); r=rng(seed)
    x0,y0=center
    for i in range(count):
        angle=r.uniform(-math.pi,0); speed=r.uniform(105,305)
        x=x0+math.cos(angle)*speed*u; y=y0+math.sin(angle)*speed*u+95*u*u
        size=r.randint(4,10); color=r.choice((GOLD,MINT,CORAL,CREAM,BLUE))
        if i%4==0: star(d,x,y,size,color)
        else: d.rounded_rectangle((x-size,y-size*.55,x+size,y+size*.55),radius=2,fill=color)

def props_at(concept,i,u,local,lead,seed):
    """Render physical story states in the world; independent of camera and captions."""
    im=Image.new('RGBA',(W,H)); d=ImageDraw.Draw(im)
    center=360; y=340
    if concept=='tabs':
        places=[(224,325),(482,300),(337,240),(395,395),(160,430),(540,425),(310,475)]
        if i<2:
            for j,(x,yy) in enumerate(places):
                if i==0: a=pop((u-.035*j)/.32); a=max(.72 if j<3 else .12,a)
                else: a=1-ease((u-.045*j)/.31)
                if a<.09: continue
                x=lerp(center,x,a); yy=lerp(y,yy,a)+6*math.sin(local*3+j)
                tab(im,x,yy,168*a,93*a,(CREAM,BLUE,MINT,GOLD)[j%4]) if a>.32 else None
        if i==2 or (i==1 and u>.48):
            a=pop((u-.48)/.35) if i==1 else 1+.065*math.sin(local*7)
            a=max(.4,a)
            tab(im,center,y,205*a,125*a,GOLD,'music')
            if i==2:
                for j in range(4):
                    angle=local*1.7+j*math.pi/2
                    star(d,center+math.cos(angle)*130,y+math.sin(angle)*88,9,GOLD)
    elif concept=='checklist':
        if i==0: h=lerp(200,340,ease(u/.65)); w=238
        elif i==1: h=lerp(340,152,ease(u/.6)); w=lerp(238,176,ease(u/.6))
        else: h=152;w=176
        cy=347
        box=card(im,center,cy,w,h,CREAM,17)
        d=ImageDraw.Draw(im)
        if i==0 or (i==1 and h>180):
            for j in range(max(1,int((h-46)/42))):
                yy=box[1]+36+j*40
                d.rounded_rectangle((box[0]+22,yy-11,box[0]+44,yy+11),radius=4,outline=INK,width=3)
                d.rounded_rectangle((box[0]+58,yy-4,box[2]-26-(j%3)*12,yy+4),radius=4,fill=(141,143,133))
        else:
            d.rounded_rectangle((center-46,cy-46,center+46,cy+46),radius=15,fill=(221,239,216),outline=(64,133,109),width=5)
            if i==2 and u>.12: check(d,center,cy,44*max(.45,pop((u-.12)/.2))); confetti(im,seed,max(0,(u-.12)*1.0),(center,cy),23)
    elif concept=='battery':
        val=.04 if i==0 else lerp(.04,1,ease(u/.8)) if i==1 else 1
        cy=y; box=card(im,center,cy,286,135,CREAM,24)
        d.rounded_rectangle((box[2]-3,cy-28,box[2]+19,cy+28),radius=6,fill=CREAM)
        bx=(box[0]+17,box[1]+18,box[2]-17,box[3]-18)
        d.rounded_rectangle(bx,radius=17,fill=(61,67,61))
        end=bx[0]+max(11,(bx[2]-bx[0])*val)
        d.rounded_rectangle((bx[0],bx[1],end,bx[3]),radius=13,fill=CORAL if i==0 else MINT)
        if i==1: d.polygon([(center+4,cy-38),(center-24,cy+8),(center-3,cy+8),(center-10,cy+39),(center+28,cy-9),(center+8,cy-9)],fill=GOLD)
        else: text(d,(center,cy),f'{round(val*100)}%',39,CREAM if i==0 else INK)
        if i==2:
            for j in range(5): star(d,center+math.cos(j*1.26+local)*170,cy+math.sin(j*1.26+local)*100,7,GOLD)
    elif concept=='storm':
        x=center if i==0 else lerp(center,865,ease(u/.8)) if i==1 else 900
        if i<2:
            for xx,yy,r in ((x-75,y,56),(x-14,y-35,74),(x+63,y-8,62)):
                d.ellipse((xx-r,yy-r,xx+r,yy+r),fill=(103,121,142),outline=(153,170,184),width=3)
            d.rounded_rectangle((x-125,y-18,x+122,y+54),radius=35,fill=(103,121,142))
            for j in range(13):
                xx=x-100+(j*37)%200; yy=y+75+(local*180+j*27)%165
                d.line((xx,yy,xx-6,yy+20),fill=(138,193,231),width=5)
        if i>0:
            r=72* (ease((u-.35)/.55) if i==1 else 1+.03*math.sin(local*4))
            if r>2:
                for j in range(12):
                    angle=j*math.pi/6+local*.25
                    d.line((center+math.cos(angle)*r*1.25,y+math.sin(angle)*r*1.25,center+math.cos(angle)*r*1.62,y+math.sin(angle)*r*1.62),fill=GOLD,width=8)
                d.ellipse((center-r,y-r,center+r,y+r),fill=GOLD,outline=CREAM,width=5)
    elif concept=='trophy':
        scale=.38 if i==0 else lerp(.38,1.65,pop(u/.75)) if i==1 else 1.65+.02*math.sin(local*4)
        if i==0: scale*=pop(u/.4)
        scale=max(.12,scale); cy=y
        # Render a shaded gold trophy on a tiny reusable transparent layer.
        obj=Image.new('RGBA',(230,225)); td=ImageDraw.Draw(obj)
        for x in (30,148): td.ellipse((x,35,x+53,102),outline=(187,126,48),width=15)
        td.rounded_rectangle((66,18,164,118),radius=42,fill=(230,161,47),outline=CREAM,width=4)
        td.rounded_rectangle((79,20,96,90),radius=7,fill=(255,223,134))
        td.rounded_rectangle((102,108,128,164),radius=7,fill=(215,141,40))
        td.rounded_rectangle((64,155,166,184),radius=9,fill=(240,183,76),outline=CREAM,width=3)
        td.rounded_rectangle((48,181,182,212),radius=9,fill=(87,62,48))
        star(td,115,67,21,CREAM)
        obj=obj.resize((int(230*scale),int(225*scale)),Image.Resampling.LANCZOS)
        im.alpha_composite(obj,(int(center-obj.width/2),int(cy-obj.height/2)))
        if i==2: confetti(im,seed,u,(center,cy),28)
    elif concept=='progress':
        if i==0:
            vals=(.18,.88); ys=(y-45,y+50)
        elif i==1:
            vals=(lerp(.18,.32,ease(u/.65)),.88); ys=(y-45,y+50+200*ease(u/.65))
        else:
            vals=(.32,);ys=(y,)
        for j,(v,cy) in enumerate(zip(vals,ys)):
            box=card(im,center,cy,288,78,CREAM,20)
            d=ImageDraw.Draw(im); x0=box[0]+15; x1=box[2]-15
            d.rounded_rectangle((x0,cy-18,x1,cy+18),radius=17,fill=(70,76,76))
            d.rounded_rectangle((x0,cy-18,x0+(x1-x0)*v,cy+18),radius=17,fill=MINT if j==0 else BLUE)
            if i==2: star(d,x0+(x1-x0)*v,cy,25,GOLD)
        if i==2: confetti(im,seed,u,(center,y),18)
    return im

def camera_box(i,local,duration,speaker):
    """Directorially distinct opening, reverse reaction and wide reveal."""
    u=local/max(.1,duration)
    if i==0:
        zoom=1.08+.10*ease(u/.55)
    elif i==1:
        zoom=1.20-.08*ease(u/.7)
    else:
        zoom=1.19-.19*ease(u/.55)
    ww=W/zoom;hh=H/zoom
    aim=(W/2 if i==2 else (312 if speaker=='berry' else 408))
    cx=lerp(W/2,aim,1 if i!=2 else 0)
    cy=H*.52
    left=max(0,min(W-ww,cx-ww/2)); top=max(0,min(H-hh,cy-hh/2))
    return (int(left),int(top),int(left+ww),int(top+hh))

def character_pose(i,local,duration,speaking,lead,amplitude):
    u=local/max(.1,duration)
    # Asymmetric reactions, pauses, anticipatory squash and body lean.
    # Mouth movement follows measured audio envelope, not a metronome.
    if speaking: pose='talk' if amplitude>.07 else ('worry' if i==0 else 'neutral')
    elif i==0: pose='worry' if lead or u>.3 else 'neutral'
    elif i==1: pose='neutral' if lead else 'happy'
    else: pose='happy'
    react=math.sin(math.pi*ease((u-.1)/.45))
    tilt=(3.5 if lead else -2.5)*math.sin(local*2.2)
    y=2*math.sin(local*2.6)
    scale=1+.013*math.sin(local*3)
    if i==0:
        tilt+=(-5 if lead else 3)*react; y-=7*react; scale-=.035*react
    elif i==1: tilt+=(5 if lead else -4)*react; y+=8*react
    else: 
        x=max(0,math.sin(local*8.5+(0 if lead else .9)))
        y+=35*x*ease(u/.2); scale+=.035*x; tilt+=5*math.sin(local*5)
    return pose,tilt,y,scale
