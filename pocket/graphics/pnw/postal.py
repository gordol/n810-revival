"""Street furniture and addresses for walkable residential entrances."""
from dataclasses import replace
import math


def lot_number(e):
    # Never pass an invented street number off as an OSM address.
    seed=round(e.x*10)*73856093 ^ round(e.z*10)*19349663
    return f'Lot {seed%9000+1000}'


# Seven straight strokes keep two sets of numbers per house inexpensive.
DIGITS=('abcdef','bc','abdeg','abcdg','bcfg','acdfg','acdefg','abc','abcdefg','abcdfg')
STROKES=dict(a=(0,5,3,6),b=(2,3,3,6),c=(2,0,3,3),d=(0,0,3,1),
             e=(0,0,1,3),f=(0,3,1,6),g=(0,2.55,3,3.45))
DARK=(.09,.14,.16)
CREAM=(1.,.91,.69)


def plaque(panel,text,u,y,d,width):
    if text.startswith('Lot '):text='L'+text[4:]
    text=text.upper()
    def rectangle(l,r,b,t,z,tone):
        panel(((l,b,z),(r,b,z),(r,t,z),(l,t,z)),tone)
    h=min(.185,width*.21)
    rectangle(u-width/2,u+width/2,y-h*.76,y+h*.76,d,DARK)
    if not all(c in '0123456789L' for c in text):
        from pnw.market_visit import lettering
        lettering(text,u-width*.45,y-h*.5,d-.009,h,panel,CREAM,board_width=.9*width)
        return
    s=min(h/6,width*.91/(4*len(text)-1))
    for i,char in enumerate(text):
        x=u+s*(i*4-(len(text)*4-1)*.5)
        for stroke in 'def' if char=='L' else DIGITS[int(char)]:
            l,b,r,t=STROKES[stroke]
            rectangle(x+l*s,x+r*s,y+(b-3)*s,y+(t-3)*s,d-.009,CREAM)


def furnish(e,ground,face,blocked,segments):
    """Prefer a clear verge in front of the stoop. Use a wall box on tight lots."""
    def panel(corners,tone):
        def world(u,y,d):
            x,z=e.point(u,d)
            return x,y,z
        a,b,c,d=(world(*p) for p in corners)
        face((a,b,c,a,c,d),tone,0.)
    def box(u,d,y,w,r,h,tone):
        base=[(u+a*w,y,d+b*r) for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]
        top=[(x,y+h,z) for x,_,z in base]
        panel(top,tone)
        for k in range(4):
            panel((base[k-1],base[k],top[k],top[k-1]),tone)
    threshold=e.main-e.landing
    plaque(panel,e.number,0.,threshold+2.47,-1.12,.90)
    def spot(u,r):
        x,z=e.point(u,0)
        # Intersect the outward ray with the road edge rather than dropping
        # bins on whichever side of the building has the nearest lane.
        reach=20.
        for a,b,dx,dz,l2,w in segments:
            cross=e.nx*dz-e.nz*dx
            if abs(cross)<.65*math.sqrt(l2):continue
            t=((a-x)*dz-(b-z)*dx)/cross
            f=((a-x)*e.nz-(b-z)*e.nx)/cross
            if 0<=f<=1 and t>0:reach=min(reach,t-(w+r+.42)*math.sqrt(l2)/abs(cross))
        if reach==20.:reach=4.
        if reach<2.7:return
        def clear(distance):
            a,b=e.point(u,-distance)
            return not blocked(a,b,r) and abs(ground(a,b)-threshold+e.drop)<1.25
        steps=math.ceil(reach)
        if all(clear(reach*i/steps) for i in range(2,steps+1)):
            return -reach
    u=2.36
    d=spot(u,.4)
    if d is None:
        u,d,y=1.08,-.17,threshold+1.02
    else:
        x,z=e.point(u,d)
        y=ground(x,z)+.93
        box(u,d,y-1.12,.072,.072,1.15,(.48,.32,.19))
        box(u,d,y-.07,.20,.31,.08,(.63,.46,.28))
    post=e.point(u,d)
    r=.27 if d<-1 else .085
    box(u,d,y,.225,r,.29,(.16,.28,.32))
    box(u,d,y+.29,.24,r+.02,.035,DARK)
    box(u,d-r-.01,y+.215,.16,.012,.027,DARK)
    plaque(panel,e.number,u,y+.115,d-r-.02,.417)
    box(u+.246,d,y+.20,.022,.019,.31,(.85,.12,.06))
    box(u+.303,d,y+.43,.077,.023,.08,(.85,.12,.06))
    bins=bed=()
    u=-2.64
    d=spot(u,.89)
    if d is not None:
        bins=e.point(u,d)
        for i,tone in enumerate(((.19,.26,.23),(.08,.32,.63))):
            a=u+(i-.5)*.75
            y=ground(*e.point(a,d))
            box(a,d,y+.05,.28,.28,.89,tone)
            box(a,d,y+.94,.31,.31,.075,DARK)
            box(a,d-.285,y+.64,.11,.01,.084,CREAM if i else DARK)
            for side in (-.25,.25):box(a+side,d+.19,y-.02,.047,.103,.20,DARK)
    u,d=2.30,-1.23
    x,z=e.point(u,d)
    if not blocked(x,z,.51):
        from pnw.habitats import draw_ground_plant,GENERIC
        bed=x,z
        y=ground(x,z)
        box(u,d,y-.08,.40,.27,.39,(.54,.29,.18))
        box(u,d,y+.31,.43,.30,.07,(.73,.44,.28))
        box(u,d,y+.38,.39,.26,.02,(.16,.10,.07))
        draw_ground_plant(x,y+.4,z,GENERIC,30,round(x+z),face)
    return replace(e,post=post,bins=bins,bed=bed)
