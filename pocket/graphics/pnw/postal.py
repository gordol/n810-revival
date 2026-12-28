"""Street furniture and addresses for walkable residential entrances."""
from dataclasses import replace
import math


def lot_seed(e):
    return round(e.x*10)*73856093 ^ round(e.z*10)*19349663


def lot_number(e):
    # Never pass an invented street number off as an OSM address.
    seed=lot_seed(e)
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


# The light buffer uses signed heights for street lamps (at least .8 m),
# 0 for flame and .5 for interior fixtures. See streetLight in rainier_scene.h.
PORCH,PATH,UPLIGHT,MOTION=.25,.125,-.25,.75


def exterior_lights(view,x,z,slots,dark):
    """Share eight light slots with street lamps. Keep motion timers local to this view."""
    hood=view.neighborhood
    street=sorted((math.hypot(u-x,v-z),u,y,v,h) for u,y,v,h in hood.lamps
                  if abs(u-x)<100 and abs(v-z)<100 and (u,v) not in dark)
    from pnw import yard_state
    homes=[]
    active={}
    for e in hood.entries[:16]:
        if abs(e.x-x)>24 or abs(e.z-z)>24:continue
        if getattr(e,'stakes',()) and yard_state.get(view,e).solar:
            for u,y,v in e.stakes:
                homes.append((math.hypot(u-x,v-z),u,y+.50,v,PATH))
        for u,y,v,h in e.fixtures:
            distance=math.hypot(u-x,v-z)
            if distance>20:continue
            if h not in (PATH,UPLIGHT) and (u,v) in dark:continue
            if h==MOTION:
                key=u,v
                last=view.porch_motion.get(key)
                in_view=distance<8 and (x-u)*e.nx+(z-v)*e.nz>.42*distance
                if in_view:
                    if not last or math.hypot(x-last[0],z-last[1])>.18:last=x,z,view.age
                if not last:continue
                # Keep the last sample while stationary so a timeout cannot
                # trigger a new arrival on the following frame.
                if in_view or view.age-last[2]<14:active[key]=last
                if view.age-last[2]>=14:continue
                h=.51+.24*min(1.,(14.-view.age+last[2])/2.)
            homes.append((distance,u,y,v,h))
    view.porch_motion=active
    # Retain at least two street lights on a busy block.
    reserve=min(2,len(street),slots)
    return street[:reserve]+sorted(homes+street[reserve:])[:slots-reserve]


def verge(e,u,segments):
    """Distance from the facade to the near edge of the first crossing road."""
    x,z=e.point(u,0)
    reach=None
    for a,b,dx,dz,l2,w in segments:
        cross=e.nx*dz-e.nz*dx
        if not l2 or abs(cross)<.65*math.sqrt(l2):continue
        t=((a-x)*dz-(b-z)*dx)/cross
        f=((a-x)*e.nz-(b-z)*e.nx)/cross
        if 0<=f<=1 and t>0:
            near=t-w*math.sqrt(l2)/abs(cross)
            reach=near if reach is None else min(near,reach)
    return reach


def porch_on(e):
    # A separate circuit from the windows, including empty homes.
    return (lot_seed(e)//127)%5>=2


def mail_slot(e):
    return e.floors==1 and lot_seed(e)%5==3


def lockers(panel,count):
    """Local face of the shared letter boxes and larger parcel compartments."""
    def front(l,r,b,t,d,tone):
        panel(((l,b,d),(r,b,d),(r,t,d),(l,t,d)),tone)
    front(-.62,.62,.18,1.92,0,DARK)
    for x in (-.62,.62):
        panel(((x,.18,0),(x,1.92,0),(x,1.92,.19),(x,.18,.19)),DARK)
    panel(((-.62,1.92,0),(.62,1.92,0),(.62,1.92,.19),(-.62,1.92,.19)),DARK)
    for i in range(count):
        y=1.77-i*.292
        front(-.58,.008,y-.257,y,-.012,(.46,.55,.55))
        front(-.53,-.17,y-.082,y-.056,-.02,DARK)
        plaque(panel,str(i+1),-.32,y-.173,-.024,.16)
        front(-.09,-.055,y-.173,y-.13,-.026,CREAM)
    for y in (.23,.99):
        front(.04,.58,y,y+.73,-.012,(.18,.39,.44))
        front(.08,.113,y+.24,y+.48,-.024,CREAM)
    from pnw.market_visit import lettering
    lettering('PARCEL',.07,1.77,-.02,.105,panel,CREAM,board_width=.48)


def furnish(e,ground,face,blocked,segments):
    """Prefer a clear verge in front of the stoop. Use a wall box on tight lots."""
    def panel(corners,tone,material=0.):
        def world(u,y,d):
            x,z=e.point(u,d)
            return x,y,z
        a,b,c,d=(world(*p) for p in corners)
        face((a,b,c,a,c,d),tone,material)
    def box(u,d,y,w,r,h,tone,material=0.):
        base=[(u+a*w,y,d+b*r) for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]
        top=[(x,y+h,z) for x,_,z in base]
        panel(top,tone,material)
        for k in range(4):
            panel((base[k-1],base[k],top[k],top[k-1]),tone,material)
    threshold=e.main-e.landing
    plaque(panel,e.number,0.,threshold+2.47,-1.12,.90)
    seed=lot_seed(e)
    # A shared bank belongs opposite the lift on the street floor.
    if e.floors>1:
        post=e.point(1.12,.82)
    elif mail_slot(e):
        post=e.point(0,-.38)
    else:
        u=2.36
        reach=verge(e,u,segments) if seed%5!=1 else None
        curb=reach and reach>=3.52 and reach<=20.
        if curb:
            d=.82-reach
            x,z=e.point(u,d)
            curb=(abs(ground(x,z)-threshold+e.drop)<1.25 and
                  all(not blocked(*e.point(u,d*i/12),.40) for i in range(3,13)))
        if curb:
            y=ground(x,z)+.94
            box(u,d,y-1.12,.072,.072,1.15,(.48,.32,.19))
            box(u,d,y-.07,.20,.31,.08,(.63,.46,.28))
            box(u+.246,d,y+.20,.022,.019,.31,(.85,.12,.06))
            box(u+.303,d,y+.43,.077,.023,.08,(.85,.12,.06))
        else:
            u,d,y=1.08,-.17,threshold+1.02
        post=e.point(u,d)
        r=.27 if curb else .085
        box(u,d,y,.225,r,.29,(.16,.28,.32))
        box(u,d,y+.29,.24,r+.02,.035,DARK)
        box(u,d-r-.01,y+.215,.16,.012,.027,DARK)
        plaque(panel,e.number,u,y+.115,d-r-.02,.417)
    bins=bed=()
    # Tuck bins by a side wall where possible. Some are out at the curb.
    u=-2.64
    reach=verge(e,u,segments)
    spots=[]
    if seed%6==2 and reach and 4<reach<18:spots.append((u,1.36-reach))
    left=e.sides[0] if e.sides else e.width
    spots.extend(((-left-1.6,1.25),(-left+.98,-1.22),(-3.88,-1.25)))
    d=None
    for lateral,depth in spots:
        x,z=e.point(lateral,depth)
        if not blocked(x,z,.89) and abs(ground(x,z)-threshold+e.drop)<1.25:
            u,d=lateral,depth
            break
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
    # Keep residential fixtures separate from municipal repair targets.
    fixtures=[]
    def fixture(u,d,y,kind):
        px,pz=e.point(u,d)
        fixtures.append((px,y,pz,kind))
    metal=(.14,.16,.17)
    glass=(.83,.76,.62)
    box(.96,-.09,threshold+1.66,.105,.09,.34,metal)
    box(.96,-.21,threshold+1.70,.085,.06,.21,glass,.293 if porch_on(e) else 0.)
    box(.96,-.21,threshold+1.91,.115,.09,.055,metal)
    if porch_on(e):fixture(.96,-.25,threshold+1.8,PORCH)
    if seed%3==0:
        box(-.86,-1.14,threshold+2.2,.19,.07,.13,metal)
        box(-.86,-1.20,threshold+2.19,.15,.04,.09,glass)
        fixture(-.86,-1.23,threshold+2.22,MOTION)
    stakes=[]
    for u in (-1.65,1.65):
        d=-2.14
        x,z=e.point(u,d)
        if blocked(x,z,.23) or abs(ground(x,z)-threshold+e.drop)>.55:continue
        y=ground(x,z)
        if seed%5>=3:
            box(u,d,y-.06,.023,.023,.4,metal)
            box(u,d,y+.34,.056,.056,.085,glass,.2935)
            box(u,d,y+.425,.08,.08,.026,metal)
            fixture(u,d,y+.38,PATH)
        elif e.floors==1 and all(math.dist((x,z),p)>1.0 for p in (bins,bed,post) if p):
            stakes.append((x,y,z))
    if seed%7>=5:
        # Ground-mounted solar uplight close to the siding, away from stairs.
        u,d=-min(2.8,e.width-.30),-.48
        x,z=e.point(u,d)
        if e.wings and not blocked(x,z,.16):
            y=ground(x,z)
            box(u,d,y-.04,.052,.052,.18,metal)
            box(u,d,y+.14,.104,.094,.098,metal)
            box(u,d,y+.238,.086,.076,.014,glass,.2935)
            fixture(u,d,y+.26,UPLIGHT)
    edge=verge(e,0.,segments)
    curb=e.point(0,-edge-1.2) if edge and 2.5<edge<24 else ()
    return replace(e,post=post,bins=bins,bed=bed,fixtures=tuple(fixtures),stakes=tuple(stakes),curb=curb)
