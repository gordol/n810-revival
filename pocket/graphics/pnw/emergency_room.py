"""Small emergency departments inside mapped hospital entrances."""
import math
from pnw.shop_floor import fixtures,INK,WHITE,STEEL
from pnw.market_life import shopper

TEAL=(.12,.42,.44)
RED=(.71,.10,.09)


def render(room,panel):
    w,end=room.width,room.depth
    box,label=fixtures(panel)
    box(0,.12,2.51,2*w,.34,.72,RED)
    label('EMERGENCY',0,-.08,2.70,2*w-.42,.33)
    for i in (-1,0,1):
        for d in (1.7,end*.62):
            box(i*2.5,d,3.17,.46,2.5,.07,WHITE,.247)
    # Reception, queue and waiting chairs, leaving a clear central corridor.
    box(-2.36,2.02,.03,2.38,.64,1.,TEAL)
    box(-2.36,2.02,1.03,2.46,.76,.08,WHITE)
    box(-2.83,2.,1.11,.49,.1,.32,INK)
    box(-2.36,2.1,2.35,2.6,.14,.51,TEAL)
    label('TRIAGE',-2.36,2.,2.48,2.26,.23)
    for i in range(4):
        u=1.24+.66*i
        box(u,2.35,.41,.57,.52,.10,TEAL)
        box(u,2.59,.48,.57,.08,.53,TEAL)
        for off in (-.21,.21):box(u+off,2.35,.02,.05,.46,.39,STEEL)
    for side in (-1,1):
        u=side*2.66
        d=end-2.0
        box(u,d,.21,.68,1.6,.36,STEEL)
        box(u,d,.58,1.,2.18,.12,INK)
        box(u,d,.70,.96,2.13,.18,WHITE)
        box(u,d+.73,.88,.73,.39,.13,(.78,.86,.88))
        box(u,d-.32,.88,.97,1.37,.065,(.40,.68,.72))
        for j in (-1,1):box(u+j*.51,d,.72,.045,1.1,.31,STEEL)
        box(u,d+1.83,.02,2.36,.09,1.86,(.66,.76,.74))
        box(u,d+1.72,1.33,.78,.14,.51,INK)
        for j in range(12):
            h=.19 if j%6==2 else -.09 if j%6==3 else 0.
            panel(((u-.30+j*.05,1.53,d+1.64),(u-.25+j*.05,1.53+h,d+1.64),
                   (u-.25+j*.05,1.55+h,d+1.64),(u-.30+j*.05,1.55,d+1.64)),(.28,.97,.62),.247)
        box(u,d-1.4,2.52,2.4,.1,.4,TEAL)
        label('01' if side<0 else '02',u,d-1.47,2.61,1.,.22)
        for i in range(7):
            box(side*(w-.2-i*.116),d-1.4+.05*(i%2),.16,.13,.09,2.35,(.58,.75,.73) if i%2 else (.45,.65,.66))
    box(0,end-.18,.04,2.1,.18,2.62,TEAL)
    box(0,end-.30,.05,.04,.07,2.6,STEEL)
    label('STAFF',0,end-.31,2.13,1.85,.23)


def patients(view,room):
    return [key for key,(name,until) in view.foot_contacts.admissions.items()
            if name.casefold()==room.name.casefold() and until>view.age][:2]


def actors(view,room,ground,worker):
    def person(u,d,identity,angle=0.,kind=0):
        x,z=room.point(u,d)
        return kind,x,room.floor(ground,x,z)+.03,z,math.degrees(math.atan2(room.nx,room.nz))+angle,12.5,identity
    yield person(-2.31,2.77,worker[6] if worker else shopper(room.name,50))
    u,d=room.local(*view.camera[:2])
    alert=abs(u)<1.3 and d>room.depth-2.45
    yield person(.1 if alert else .82,room.depth-(1.42 if alert else .75),shopper(room.name,51))


def visitors(view,room,ground):
    for i,(kind,identity) in enumerate(patients(view,room)):
        # Ambulatory patients wait beside their assigned treatment bay.
        x,z=room.point(1.65 if i else -1.65,room.depth-2.)
        yaw=math.degrees(math.atan2(room.nx,room.nz))+(-90 if i else 90)
        yield kind,x,room.floor(ground,x,z)+.03,z,yaw,12.5,identity


def action(view,room,visit=False):
    u,d=room.local(*view.camera[:2])
    if abs(u)<1.3 and d>room.depth-2.45:return 'Security · staff only'
    beds=patients(view,room)
    for i,key in enumerate(beds):
        if math.hypot(u-(1.65 if i else -1.65),d-room.depth+2.)<1.45:
            if visit:view.foot_contacts.visited.add(key)
            return 'Visited · bay 0'+str(i+1) if key in view.foot_contacts.visited else 'Visit bay 0'+str(i+1)
    return f'Triage · {len(beds)} in care'
