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


def pump(box,u,top,tone):
    cream=(.85,.85,.78)
    box(u,0,1.26,1.38,.01,.14,(.42,.43,.42))
    box(u,0,.19,.19,.08,top,cream)
    box(u,.26,1.,.6,.14,1.64,cream)
    box(u,.26,1.03,.64,.16,.70,tone)
    box(u,.575,.64,.02,.93,1.35,(.10,.16,.19))
    box(u,.593,.46,.015,1.15,1.29,(.65,.83,.68),.247)
    for i,c in enumerate(((.89,.67,.08),(.72,.18,.09),(.12,.54,.27))):
        box(u-.21+.21*i,.593,.17,.02,.76,.86,c)
    for side in (-1,1):
        box(u,side*.82,.13,.13,0,.78,(.97,.65,.07))
        box(u,side*.82,.14,.14,.55,.68,cream)
        box(u+side*.55,.36,.07,.09,.32,1.42,(.09,.1,.11))
        box(u+side*.49,.36,.19,.09,1.34,1.45,tone)
    box(u,0,1.45,1.3,top-.15,top-.10,(.97,.94,.80),.247)


def canopy(points,triangles,ground,face,height,station=None):
    """An open mapped roof, with dispensers only at a matching fuel POI."""
    if not triangles:return
    shade=(.76,.76,.72)
    tone=fascia('fuel',station[4] or station[2]) if station else (.38,.41,.43)
    base=max(ground(*p) for p in points)
    top=base+max(2.5,height)
    for tri in triangles:
        face([(x,top,z) for x,z in tri],shade,0.)
        face([(x,top-.3,z) for x,z in reversed(tri)],shade,0.)
    for a,b in zip(points,points[1:]+points[:1]):
        u,v,w,q=[(p[0],top-h,p[1]) for p,h in ((a,0),(b,0),(b,.3),(a,.3))]
        face((u,v,w,u,w,q),tone,0.)
    cx=sum(x for x,z in points)/len(points)
    cz=sum(z for x,z in points)/len(points)
    for x,z in points[::max(1,math.ceil(len(points)/4))]:
        u,v=.78*x+.22*cx,.78*z+.22*cz
        furniture(u,v,ground,face)(0,0,.18,.18,0,top-ground(u,v),shade)
    if station:
        a,b=max(zip(points,points[1:]+points[:1]),key=lambda edge:math.dist(*edge))
        for side in (-.24,.24):
            x,z=cx+side*(b[0]-a[0]),cz+side*(b[1]-a[1])
            pump(furniture(x,z,ground,face),0,top-.30-ground(x,z),tone)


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
        pump(box,u,top,tone)
    base=ground(x,z)
    def panel(quad,color):
        for side in (-1,1):
            ps=[(x+side*a,base+b,z+side*(1.71+d)) for a,b,d in quad]
            face((ps[0],ps[1],ps[2],ps[0],ps[2],ps[3]),color,.247)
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
    if kind=='goats':
        coat=(.72,.65,.52)
        oval(0,.66,0,.52,.29,.21,coat)
        oval(.42,.87,0,.15,.27,.135,coat)
        oval(.57,1.,0,.21,.14,.12,coat)
        oval(.7,.94,0,.11,.09,.09,(.26,.21,.16))
        for side in (-1,1):
            oval(.49,1.04,.13*side,.12,.045,.078,coat)
            oval(.63,1.04,.1*side,.02,.02,.02,(.09,.06,.03))
            face((point(.43,1.09,.08*side),point(.53,1.09,.08*side),point(.34,1.34,.07*side)),(.4,.31,.19),0.)
            for u in (-.34,.32):
                oval(u,.3,.12*side,.054,.31,.053,coat)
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
