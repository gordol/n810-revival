"""Compact forecourts, produce stands and lamps at mapped roadside sites."""
import math

from pnw.storefronts import fascia
from pnw.market_visit import lettering


def furniture(x,z,ground,face):
    base=ground(x,z)
    def box(u,v,width,depth,bottom,top,color,material=0.):
        ring=[(x+u+w*width/2,z+v+d*depth/2) for w,d in ((-1,-1),(-1,1),(1,1),(1,-1))]
        low=[(a,base+bottom,b) for a,b in ring]
        high=[(a,base+top,b) for a,b in ring]
        for i in range(4):
            j=(i+1)%4
            face((low[i],high[i],high[j],low[i],high[j],low[j]),color,material)
        face((high[0],high[1],high[2],high[0],high[2],high[3]),color,material)
    return box


def venue(x,z,name,category,brand,ground,face):
    box=furniture(x,z,ground,face)
    cream=(.85,.85,.78)
    if category=='shop=farm':
        box(0,0,3.8,1.5,.12,.94,(.44,.30,.18))
        for u in (-1.7,1.7):box(u,0,.12,.12,.9,2.45,(.40,.30,.20))
        box(0,0,4.1,2.1,2.4,2.55,(.33,.47,.29))
        for i,tone in enumerate(((.65,.17,.09),(.46,.59,.20),(.85,.55,.12))):
            box((i-1)*1.13,0,1.,1.05,.94,1.13,tone)
        return
    label=(brand or name).casefold()
    travel=category=='highway=services' or label in ("love's",'pilot','flying j') or 'travel center' in label
    top=5. if travel else 3.8
    tone=fascia('fuel',brand or name)
    width=9. if travel else 6.4
    box(0,0,width,3.4,top,top+.32,tone)
    box(0,0,width,3.4,top-.08,top,cream)
    for side in (-1,1):
        u=side*(width*.29)
        box(u,0,.19,.19,.08,top,cream)
        box(u,.26,1.,.6,.04,1.48,cream)
        box(u,.26,1.03,.64,.16,.70,tone)
        box(u,.575,.50,.02,.93,1.22,(.10,.16,.19))
    base=ground(x,z)
    def panel(quad,color):
        ps=[(x+a,base+b,z+1.71+d) for a,b,d in quad]
        face((ps[0],ps[1],ps[2],ps[0],ps[2],ps[3]),color,0.)
    lettering(name.upper()[:28],-width*.47,top+.025,.01,.25,panel,cream,board_width=width*.94)


def lamp(x,z,mount,kind,height,ground,face):
    try:h=float(str(height).removesuffix(' m'))
    except ValueError:h=0.
    pedestrian=mount in ('bollard','low','post_top') or 0<h<4.5
    h=max(.8,min(30.,h)) if math.isfinite(h) and h>0 else (3.4 if pedestrian else 7.8)
    box=furniture(x,z,ground,face)
    steel=(.29,.32,.33)
    box(0,0,.16,.16,0,h,steel)
    arm=0 if pedestrian else 1.15
    if arm:box(arm/2,0,arm,.12,h-.08,h+.05,steel)
    glow=(.98,.62,.24) if 'sodium' in kind else (.91,.93,.84)
    box(arm,0,.45 if pedestrian else .64,.38,h-.25,h-.06,glow,.247)
    box(arm,0,.62 if pedestrian else .72,.46,h-.06,h+.08,steel)
    return x+arm,ground(x,z)+h-.25,z,h if 'sodium' in kind else -h


def farm_detail(x,z,kind,ground,face):
    """Small stationary farm animals and flower clusters inside mapped plots."""
    from pnw.river_camp import ellipsoid
    import random
    rng=random.Random(round(x*10)*73856093 ^ round(z*10)*19349663)
    angle=rng.uniform(0.,math.tau)
    sn,cs=math.sin(angle),math.cos(angle)
    y=ground(x,z)
    def point(u,h,v):
        return x+u*cs-v*sn,y+h,z+u*sn+v*cs
    def triangle(a,b,c,tone,material):
        face([point(v.x,v.y,v.z) for v in (a,b,c)],tone,material)
    def oval(u,h,v,rx,ry,rz,tone):
        ellipsoid(triangle,u,h,v,rx,ry,rz,tone)
    if kind=='flowers':
        petals=rng.choice(((.89,.72,.19),(.70,.50,.74),(.90,.86,.76)))
        for _ in range(12):
            u,v=rng.uniform(-.5,.5),rng.uniform(-.5,.5)
            h=rng.uniform(.18,.46)
            face((point(u,0,v),point(u+.025,h,v),point(u+.05,0,v)),(.22,.43,.16),0.)
            for i in range(4):
                a=i*math.pi/2
                tip=point(u+.065*math.cos(a),h+.025,v+.065*math.sin(a))
                side=point(u+.035*math.cos(a+.9),h+.02,v+.035*math.sin(a+.9))
                face((point(u,h,v),tip,side),petals,0.)
        return
    box=furniture(x,z,ground,face)
    if kind=='chickens':
        plumage=rng.choice(((.70,.36,.16),(.87,.81,.67),(.30,.26,.21)))
        oval(0,.28,0,.27,.18,.15,plumage)
        oval(.20,.48,0,.09,.12,.08,plumage)
        oval(.20,.59,0,.065,.035,.028,(.69,.11,.09))
        face((point(.27,.50,-.025),point(.36,.47,0),point(.27,.47,.025)),(.85,.59,.19),0.)
        face((point(-.12,.27,-.07),point(-.37,.54,0),point(-.21,.28,.06)),plumage,0.)
        for side in (-.07,.07):
            u,_,v=point(.01,0,side)
            box(u-x,v-z,.023,.025,0,.15,(.68,.47,.22))
        return
    cow=kind=='cattle'
    size=1. if cow else .55
    hide=rng.choice(((.35,.20,.12),(.14,.12,.10),(.50,.29,.17))) if cow else (.80,.79,.71)
    feet=(.17,.14,.12)
    oval(0,1.06*size,0,.94*size,.47*size,.36*size,hide)
    oval(.85*size,1.17*size,0,.35*size,.28*size,.22*size,hide)
    oval(1.09*size,1.04*size,0,.19*size,.13*size,.19*size,feet)
    for side in (-1,1):
        oval(.78*size,1.37*size,.21*size*side,.15*size,.065*size,.12*size,hide)
        for along in (-.62,.56):
            u,_,v=point(along*size,0,side*.20*size)
            box(u-x,v-z,.15*size,.14*size,0,.93*size,hide)
            box(u-x,v-z,.16*size,.15*size,0,.13*size,feet)
