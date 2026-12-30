"""Retained construction stages. Only the load in motion needs a moving tile."""
from array import array
import math
import random

from pnw.homestead import FLOOR,SHOP,depth
from pnw.world_edits import Edit

WOOD=(.49,.286,.146)
CUT=(.72,.51,.28)
IRON=(.16,.19,.19)


def draw_yard(p,b,ground,quad,log,face):
    o=p.frame
    y=p.yard
    s=y.stage
    rng=random.Random(round(p.x*83+p.z*179))
    base=ground(p.x,p.z)
    def pt(x,z,h):
        a,c=o.point(x,z)
        return a,base+h,c
    def soil(x,z,h):
        a,c=o.point(x,z)
        return a,ground(a,c)+h,c
    def beam(x,z,h,u,v,k,r=.085,color=WOOD):
        log(pt(x,z,h),pt(u,v,k),r,1,color,9)
    def board(x,z,h,w,d,t,color):
        a,c,e,f=[pt(x+i*w/2,z+j*d/2,h) for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))]
        top=[(u,v+t,q) for u,v,q in (a,c,e,f)]
        quad(*top,color,.476 if color==CUT or color==WOOD else 0.)
        for i in range(4):
            quad((a,c,e,f)[i-1],(a,c,e,f)[i],top[i],top[i-1],tuple(.76*r for r in color))
    grove=y.grove(p)
    for i,planted in enumerate(y.trees):
        a,c=y.location(p,i)
        def fir(u,v,h):
            x,z=grove.point((i-1)*2.4+u,7+v)
            return x,ground(a,c)+h,z
        if planted<=0:
            log(fir(0,0,-.1),fir(0,0,.27),.18,.91)
            log(fir(0,0,.26),fir(0,0,.28),.15,1,CUT)
            for j in range(-planted):
                def trunk(t):
                    x,z=grove.point((i-1)*2.4+.33+j*.32,6.9-t)
                    return x,ground(x,z)+.14,z
                log(trunk(0),trunk(2.1),.137,.89)
                log(trunk(2.1),trunk(2.12),.118,1,CUT)
            continue
        h=(.72,1.95,3.6,5.8)[min(b.day-planted,3)]*(.94+.04*i)
        log(fir(0,0,-.15),fir(0,0,h),h*.032,.035)
        for j in range(84):
            t=.19+.8*j/84
            angle=j*2.4+i
            r=(1-t)**.73*h*rng.uniform(.15,.26)
            u,v=math.cos(angle)*r,math.sin(angle)*r
            rise=h*t
            root=fir(0,0,rise)
            tip=fir(u,v,rise-.21*r)
            if j%2==0:log(root,tip,.014,.23,sides=4)
            for branch in range(3):
                t0=.28+.22*branch
                side=(-1)**(j+branch)
                tip2=fir(u*t0-side*v*.32,v*t0+side*u*.32,rise-.29*r)
                quad(fir(u*t0*.7,v*t0*.7,rise-.16*r),tip2,
                     fir(u*(t0+.2)-side*v*.23,v*(t0+.2)+side*u*.23,rise-.33*r),
                     fir(u*(t0+.24),v*(t0+.24),rise-.2*r),(.085,.202,.112))
            for side in (-1,1):
                shade=rng.uniform(.72,1.1)*(.76+t*.4)
                quad(root,fir(.46*u-side*.25*v,.46*v+side*.25*u,rise-.23*r),
                     tip,fir(.6*u,.6*v,rise+.04*r),tuple(shade*k for k in (.102,.29,.132)))
    # Sawbuck, stacked lengths and planed boards at the opposite end.
    for x in (-2.23,-1.54):
        for k in (-1,1):
            log(soil(x,-3.04+.32*k,-.08),soil(x,-3.04-.22*k,.87),.046)
    log(soil(-2.29,-3.04,.4),soil(-1.47,-3.04,.4),.041)
    for i in range(y.logs):
        z=-3.32+.26*(i%3)
        h=.76+.23*(i//3)
        log(soil(-2.82,z,h),soil(-.91,z,h),.125,.92)
    for i in range(y.boards):
        board(2.1,-3.57+.205*(i%4),.19+.061*(i//4),1.84,.19,.055,CUT)
    if not s:return
    if s<FLOOR:
        earthwork(y,soil,face,log,rng)
    if s>=3:
        for x in (-1.35,0,1.35):
            for z in (-1.1,1.1):
                log(pt(x,z,-.68),pt(x,z,.16),.217,.85,(.44,.42,.38),7)
    if s<FLOOR:return
    # Mortared perimeter below the deck. Skirt follows sloping ground.
    for k in (-1,1):
        for i in range(12):
            x=-1.375+.25*i
            c=rng.uniform(.26,.385)
            board(x,k*1.205,-.51,.248,.145,.66,(c,c*.97,c*.89))
        for i in range(10):
            z=-1.08+.24*i
            c=rng.uniform(.26,.37)
            board(k*1.42,z,-.51,.14,.24,.66,(c,c*.97,c*.89))
    for x in (-1.36,0,1.36):beam(x,-1.25,.095,x,1.25,.095)
    for j in range(16):
        board(0,-1.2+.16*j,.155,3.,.159,.075,tuple(k*(.85+.09*math.sin(j*1.8)) for k in CUT))
    board(0,-1.45,.035,1.23,.35,.085,WOOD)
    if s>=5:
        for x in (-1.39,1.39):
            for z in (-1.16,1.16):beam(x,z,.2,x,z,2.55,.118)
    for n in range(14):
        h=.315+.16*n
        tone=tuple(k*(.85+.14*math.cos(n*2.4)) for k in WOOD)
        if s>=6:
            if 6<=n<=10:
                for k in (-1,1):beam(.56*k,1.16,h,1.54*k,1.16,h,.09,tone)
            else:beam(-1.54,1.16,h,1.54,1.16,h,.09,tone)
        for k in (-1,1):
            if s>=(7 if k<0 else 8):
                if 6<=n<=10:
                    for side in (-1,1):beam(1.39*k,.43*side,h,1.39*k,1.33*side,h,.09,tone)
                else:beam(1.39*k,-1.33,h,1.39*k,1.33,h,.09,tone)
            if s>=9:beam(.56*k,-1.16,h,1.54*k,-1.16,h,.09,tone)
    if s>=6:
        for h in (1.14,2.):board(0,1.16,h,1.31,.29,.066,CUT)
        for x in (-.56,0,.56):beam(x,1.16,1.16,x,1.16,2.,.04,CUT)
    if s>=9:
        for k in (-1,1):beam(.58*k,-1.16,.22,.58*k,-1.16,2.47,.087,CUT)
        beam(-.66,-1.16,2.39,.66,-1.16,2.39,.11)
    if s>=10:
        beam(0,-1.56,3.55,0,1.56,3.55)
        for k in (-1,1):
            for j in range(7):
                z=-1.45+j*.48
                beam(0,z,3.54,1.71*k,z,2.31,.06)
            for i in range(7):
                r=1.35-.19*i
                beam(-r,1.16*k,2.54+i*.14,r,1.16*k,2.54+i*.14,.081)
            if s<(11 if k<0 else 12):continue
            for j in range(10):
                for i in range(12):
                    def shingle(t,u):
                        return pt(k*t,u,3.69-.72*t+.008*j)
                    a=1.61-.18*j
                    z=-1.63+i*.27
                    tone=rng.uniform(.8,1.15)
                    quad(shingle(a,z),shingle(a+.24,z),shingle(a+.24,z+.272),shingle(a,z+.272),
                         tuple(c*tone for c in (.198,.252,.232)))
    if s>=13:
        board(-.94,0,.23,.61,1.91,.28,WOOD)
        board(-.94,0,.51,.64,1.91,.104,(.16,.36,.33))
        board(-.94,.69,.62,.6,.38,.104,(.77,.68,.48))
        board(.95,-.68,.24,.49,.45,.64,IRON)
        beam(.95,-.68,.83,.95,-.68,3.46,.081,IRON)
        beam(.95,-.68,3.45,.95,-.68,3.51,.134,IRON)
    if s>=SHOP:
        for x in (.57,1.13):
            for z in (.44,.92):beam(x,z,.22,x,z,.98,.052)
        board(.85,.68,.98,.82,.7,.085,CUT)
        beam(.62,.45,1.09,.62,.91,1.09,.034)
        beam(.53,.89,1.11,.75,.89,1.11,.062,IRON)


def carried_tile(v,origin):
    from pnw.fieldcraft import region
    from pnw.field_shelter import woodwork
    from pnw.regional_scenery import FlightTile,mesh_writer
    b=v.career.fieldbook
    if v.third_person:return
    if not any(p.yard and p.yard.load and p.area==region(v) for p in b.sites):return
    data=array('f')
    x,z,yaw=v.camera[:3]
    _,log=woodwork(mesh_writer(data),random.Random(7))
    o=Edit('camp',x,z,yaw)
    level=v.walk_height(x,z)-origin.y
    def pt(u,d,h):
        a,c=o.point(u,d)
        return a,level+h,c
    h=1.18+.022*math.sin(v.gait.phase)
    log(pt(.34,-1.,h),pt(.34,1.08,h),.113,.84)
    log(pt(.34,1.08,h),pt(.34,1.09,h),.093,1,CUT)
    return FlightTile(memoryview(data))


def earthwork(y,soil,face,log,rng):
    """Concentric irregular contours, loose spoil, gravel and severed roots."""
    def ground(a,r):
        u,d=math.cos(a),math.sin(a)
        scale=r/(u**4+d**4)**.25
        return 1.5*u*scale,1.28*d*scale
    last=None
    for r in (0.,.28,.49,.58,.64,.70,.75,.8,.84,.88,.92,.96,1.,1.025,1.07):
        ring=[]
        colors=[]
        for j in range(72):
            a=j*math.tau/72
            x,z=ground(a,r+(rng.uniform(-.014,.014) if .01<r<1 else 0))
            cut=depth(y,x,z)
            clod=rng.uniform(-.015,.016)*min(1.,r*3)
            lip=.034+.022*math.cos(a*17) if .88<r<=1.025 else -.07 if r>1.025 else 0.
            ring.append(soil(x,z,lip+clod-cut))
            # Let the rusty mineral band follow depth, including on the ramp.
            layer=math.sin(math.pi*min(1.,cut/(.35*min(y.stage,2))))
            colors.append(tuple((c+layer*k)*(1.+clod*3) for c,k in
                                zip((.225,.147,.087),(.147,.072,.034))))
        if last:
            for j,q in enumerate(ring):
                face((last[j-1],last[j],q,last[j-1],q,ring[j-1]),
                     (prior[j-1],prior[j],colors[j],prior[j-1],colors[j],colors[j-1]),.477)
        last,prior=ring,colors
    def mound(x,z,h,w,d,rise,tint):
        peak=soil(x,z,h+rise)
        for k in range(11):
            a=k*math.tau/10
            u,v=w*math.cos(a),d*math.sin(a)
            foot=soil(x+u,z+v,h-.032)
            mid=soil(x+.63*u,z+.63*v,h+rise*rng.uniform(.42,.84))
            if not k:first=mid
            if k==10:mid=first
            if k:
                color=tuple(c*(.91+.16*math.cos(a)) for c in tint)
                face((prev,mid,peak),color,.477)
                face((prev,start,foot,prev,foot,mid),color,.477)
            start,prev=foot,mid
    for j in range(11):
        x=-1.45+j*.28
        mound(x,1.65+rng.uniform(-.13,.13),0.,.48,.44,
              rng.uniform(.11,.31)*min(2,y.stage),(.366,.216,.113))
    for j in range(72):
        a=rng.random()*math.tau
        x,z=ground(a,rng.choice((rng.uniform(.18,.62),rng.uniform(.95,1.16))))
        radius=rng.uniform(.014,.074)
        c=rng.choice(((.28,.25,.21),(.34,.26,.19),(.19,.145,.094)))
        mound(x,z,-depth(y,x,z),radius,radius*.77,radius*.86,c)
    for j in range(13):
        a=rng.random()*math.tau
        x,z=ground(a,.96)
        prev=soil(x,z,.017)
        for k in range(4):
            a+=rng.uniform(-.085,.085)
            x,z=ground(a,.91-.05*k)
            tip=soil(x,z,.036-depth(y,x,z)*.8)
            log(prev,tip,.016-.003*k,.72,(.31,.193,.101),4)
            prev=tip
