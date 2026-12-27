"""Compact forecourts, produce stands and lamps at mapped roadside sites."""
import math

from pnw.storefronts import fascia
from pnw.market_visit import lettering


def furniture(x,z,ground,face,dx=1.,dz=0.):
    base=ground(x,z)
    def box(u,v,width,depth,bottom,top,color,material=0.):
        ring=[(x+dx*a-dz*b,z+dz*a+dx*b) for a,b in
              ((u-width/2,v-depth/2),(u-width/2,v+depth/2),(u+width/2,v+depth/2),(u+width/2,v-depth/2))]
        low=[(a,base+bottom,b) for a,b in ring]
        high=[(a,base+top,b) for a,b in ring]
        for i in range(4):
            j=(i+1)%4
            face((low[i],high[i],high[j],low[i],high[j],low[j]),color,material)
        face((high[0],high[1],high[2],high[0],high[2],high[3]),color,material)
    return box


def display(x,z,dx,dz,ground,face):
    """Two-sided LED digits. Use quads instead of tessellating curved numerals per island."""
    from pnw.fuel import PRICE
    base=ground(x,z)
    def price(u,h,depth,size):
        digits=f'{PRICE:.2f}'
        for side in (-1,1):
            def bar(l,r,b,t):
                vs=[(x+dx*(u-side*a*size)-dz*side*depth,base+h+y*size,z+dz*(u-side*a*size)+dx*side*depth)
                    for a,y in ((l,b),(r,b),(r,t),(l,t))]
                face((*vs[:3],vs[0],*vs[2:]),(.74,1.,.73),.247)
            left=-.35*(len(digits)-1)-.10
            for digit in digits:
                if digit=='.':
                    bar(left-.02,left+.1,0,.12)
                    left+=.2
                    continue
                segments=(0x3f,6,0x5b,0x4f,0x66,0x6d,0x7d,7,0x7f,0x6f)[int(digit)]
                for i,(a,b,c,d) in enumerate(((0,.88,.55,1),(.44,.52,.55,.88),(.44,.12,.55,.48),
                                             (0,0,.55,.12),(0,.12,.11,.48),(0,.52,.11,.88),(0,.44,.55,.56))):
                    if segments&(1<<i):bar(left+a,left+c,b,d)
                left+=.70
    return price


def price_board(site,normal,name,ground,face):
    """A two-sided roadside pylon on the paved edge, separate from the roof."""
    x,z=site
    dx,dz=normal
    tone=fascia('fuel',name)
    base=ground(x,z)
    box=furniture(x,z,ground,face,dx,dz)
    box(0,0,.38,.25,0,2.38,(.32,.33,.32))
    box(0,0,1.85,.29,2.35,4.05,tone)
    box(0,0,1.72,.32,2.44,3.35,(.06,.10,.12))
    price=display(x,z,dx,dz,ground,face)
    price(0,2.54,.17,.49)
    def panel(quad,color):
        for side in (-1,1):
            vs=[(x-side*(dx*u+dz*d),base+h,z+side*(dx*d-dz*u)) for u,h,d in quad]
            face((*vs[:3],vs[0],*vs[2:]),color,.247)
    for text,y,size in ((name.upper()[:16],3.57,.25),('REGULAR  USD PER GAL',3.15,.09)):
        lettering(text,-.79,y,.18,size,panel,(1.,.96,.84),board_width=1.58)


def pump(box,price,u,top,tone):
    cream=(.85,.85,.78)
    box(u,0,1.85,1.08,.01,.16,(.60,.59,.54))
    box(u,0,.24,.24,1.59,top,cream)
    box(u,0,1.,.6,.14,1.79,cream)
    box(u,0,1.03,.64,.16,.70,tone)
    box(u,0,1.07,.67,1.66,1.81,tone)
    box(u,0,.80,.66,.94,1.50,(.07,.13,.14))
    price(u,1.32,.343,.097)
    box(u,0,.54,.68,1.02,1.24,(.48,.67,.69))
    box(u,0,.32,.70,1.12,1.16,(.19,.31,.30))
    for i,c in enumerate(((.89,.67,.08),(.72,.18,.09),(.12,.54,.27))):
        box(u-.21+.21*i,0,.17,.65,.76,.86,c)
    for side in (-1,1):
        a=u+side*.80
        box(a,0,.13,.13,.16,.86,(.97,.65,.07))
        box(a,0,.14,.14,.65,.78,cream)
        # Hanging hose loop, return fitting and colour-coded handle.
        for offset in (.54,.68):
            box(u+side*offset,side*.11,.045,.055,.42,1.45,(.07,.08,.085))
        box(u+side*.61,side*.11,.18,.055,.38,.43,(.07,.08,.085))
        box(u+side*.56,side*.11,.085,.105,1.07,1.32,(.10,.39,.24))
        box(u+side*.58,side*.11,.23,.12,1.34,1.45,tone)
        box(u,side*1.12,1.24,.58,top-.09,top,(.97,.97,.93),.247)


def layout(points,station=True):
    """Fit pump islands in the long-axis frame. Ignore collinear survey vertices."""
    edges=list(zip(points,points[1:]+points[:1]))
    a,b=max(edges,key=lambda edge:math.dist(*edge))
    length=math.dist(a,b)
    if length<1e-6:return 1.,0.,[],(),a
    dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
    us,vs=zip(*[(x*dx+z*dz,z*dx-x*dz) for x,z in points])
    if max(vs)-min(vs)>max(us)-min(us):
        us,vs=vs,[-u for u in us]
        dx,dz=-dz,dx
    width,depth=max(us)-min(us),max(vs)-min(vs)
    def point(u,v):
        a=min(us)+u*width
        b=min(vs)+v*depth
        return a*dx-b*dz,a*dz+b*dx
    def inside(x,z):
        return sum((b>z)!=(d>z) and x<a+(c-a)*(z-b)/(d-b)
                   for (a,b),(c,d) in edges)%2
    columns=max(1,min(6,int((width+1)/5.5)))
    rows=max(1,min(3,int(depth/5.8)))
    pumps=[]
    for i in range(columns if station else 0):
        for j in range(rows):
            x,z=point((i+.5)/columns,(j+.5)/rows)
            if all(inside(x+u*dx-v*dz,z+u*dz+v*dx) for u in (-1,1) for v in (-1.45,1.45)):
                pumps.append((x,z))
    posts=[]
    for i,(x,z) in enumerate(points):
        a,b=points[i-1],points[(i+1)%len(points)]
        if abs((x-a[0])*(b[1]-z)-(z-a[1])*(b[0]-x))<.23*math.dist(a,(x,z))*math.dist(b,(x,z)):continue
        # Short inset along both edges keeps a near-square roof supported at all corners.
        u,v=(sum((p[j]-origin)*min(.18,.65/max(.01,math.dist(p,(x,z)))) for p in (a,b))
             for j,origin in enumerate((x,z)))
        post=(x+u,z+v) if inside(x+u,z+v) else (x,z)
        if all(math.dist(post,p)>.95 for p in posts):posts.append(post)
    return dx,dz,posts,tuple(pumps),point(.5,.09)


def delivery_pad(x,z,ground,face):
    """Flush access covers and a contrasting painted edge at the receiving point."""
    box=furniture(x,z,ground,face)
    box(0,0,1.62,.83,.071,.083,(.91,.67,.14))
    box(0,0,1.49,.70,.083,.096,(.24,.26,.27))
    for i in (-1,0,1):
        box(i*.45,0,.31,.31,.096,.12,(.55,.58,.56))
    return x,z


def canopy(points,triangles,ground,face,height,station=None,lamps=None,*,moorage=False):
    """An open mapped roof, with dispensers only at a matching fuel POI."""
    if not triangles:return (),None
    shade=(.39,.45,.48) if moorage else (.76,.76,.72)
    tone=fascia('fuel',station[4] or station[2]) if station else (.38,.41,.43)
    base=max(ground(*p) for p in points)
    top=base+max(4.2 if station else 2.5,height)
    for tri in triangles:
        if station:face([(x,ground(x,z)+.061,z) for x,z in tri],(.43,.44,.42),.249)
        face([(x,top,z) for x,z in tri],shade,0.)
        face([(x,top-.3,z) for x,z in reversed(tri)],shade,0.)
    edges=list(zip(points,points[1:]+points[:1]))
    direction=1 if sum(a*d-c*b for (a,b),(c,d) in edges)>0 else -1
    for a,b in edges:
        u,v,w,q=[(p[0],top-h,p[1]) for p,h in ((a,0),(b,0),(b,.3),(a,.3))]
        face((u,v,w,u,w,q),tone,0.)
        if station:
            lower=[(x,y-.15,z) for x,y,z in (q,w)]
            face((q,w,lower[1],q,*reversed(lower)),(.89,.88,.82),.247)
    if station:
        for a,b in sorted(edges,key=lambda edge:-math.dist(*edge))[:2]:
            run=math.dist(a,b)
            if run<4:continue
            if direction<0:a,b=b,a
            dx,dz=(b[0]-a[0])/run,(b[1]-a[1])/run
            def panel(quad,color):
                vs=[(a[0]+dx*u+dz*d,top+h,a[1]+dz*u-dx*d) for u,h,d in quad]
                face((*vs[:3],vs[0],*vs[2:]),color,.247)
            lettering(station[2].upper()[:18],0,-.274,.032,.24,panel,(.98,.97,.92),board_width=run)
    dx,dz,posts,pumps,pad=layout(points,station)
    if moorage:
        # Support long marina roofs between corners. Float a timber walk
        # along each long side, leaving the short ends open for boats.
        sides=sorted(edges,key=lambda edge:-math.dist(*edge))
        for a,b in sides[:2]:
            length=math.dist(a,b)
            if length<4:continue
            u,v=(b[0]-a[0])/length,(b[1]-a[1])/length
            x,z=(a[0]+b[0])/2,(a[1]+b[1])/2
            box=furniture(x,z,ground,face,u,v)
            box(0,direction*.6,length,1.35,-.45,.42,(.37,.29,.20))
            count=min(4,math.ceil(length/10))
            for i in range(1,count):
                posts.append((a[0]+u*length*i/count-v*direction*.6,a[1]+v*length*i/count+u*direction*.6))
    for x,z in posts:
        box=furniture(x,z,ground,face,dx,dz)
        if moorage:
            box(0,0,.5,.5,-1.,top-ground(x,z),(.28,.24,.21))
        else:box(0,0,.25,.25,0,top-ground(x,z),shade)
        if station:
            box(0,0,.37,.37,.03,.76,tone)
    if station:
        for x,z in pumps:
            pump(furniture(x,z,ground,face,dx,dz),display(x,z,dx,dz,ground,face),0,top-.30-ground(x,z),tone)
            if lamps is not None:lamps.append((x,top-.4,z,-(top-ground(x,z))))
        return pumps,delivery_pad(*pad,ground,face)
    return (),None


def venue(x,z,name,category,brand,ground,face,lamps=None):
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
    for a,b in ((-4.,0.),(0.,4.)):
        pad=[(u,ground(u,v)+.06,v) for u,v in ((x-width/2-.5,z+a),(x+width/2+.5,z+a),
                                                (x+width/2+.5,z+b),(x-width/2-.5,z+b))]
        face((*pad[:3],pad[0],*pad[2:]),(.41,.42,.41),.249)
    box(0,0,width,3.4,top,top+.32,tone)
    box(0,0,width,3.4,top-.08,top,cream)
    for side in (-1,1):
        u=side*(width*.29)
        pump(box,display(x,z,1,0,ground,face),u,top-.08,tone)
        if lamps is not None:lamps.append((x+u,ground(x,z)+top-.2,z,-top))
        for end in (-1,1):
            box(side*(width/2-.15),end*1.55,.18,.18,0,top,cream)
    base=ground(x,z)
    def panel(quad,color):
        for side in (-1,1):
            ps=[(x-side*a,base+b,z+side*(1.71+d)) for a,b,d in quad]
            face((ps[0],ps[1],ps[2],ps[0],ps[2],ps[3]),color,.247)
    lettering(name.upper()[:28],-width*.47,top+.025,.01,.25,panel,cream,board_width=width*.94)
    return ((x-width*.29,z),(x+width*.29,z)),delivery_pad(x,z+3.25,ground,face)


def lamp_profile(mount,height):
    try:h=float(str(height).removesuffix(' m'))
    except ValueError:h=0.
    pedestrian=mount in ('bollard','low','post_top') or 0<h<4.5
    h=max(.8,min(30.,h)) if math.isfinite(h) and h>0 else (3.4 if pedestrian else 7.8)
    return h,0 if pedestrian else 1.15


def lamp(x,z,mount,kind,height,ground,face,solar=False,dx=1.,dz=0.):
    h,arm=lamp_profile(mount,height)
    pedestrian=not arm
    if pedestrian:dx,dz=1.,0.
    box=furniture(x,z,ground,face,dx,dz)
    steel=(.29,.32,.33)
    box(0,0,.16,.16,0,h,steel)
    if arm:box(arm/2,0,arm,.12,h-.08,h+.05,steel)
    glow=(.98,.62,.24) if 'sodium' in kind else (.91,.93,.84)
    box(arm,0,.45 if pedestrian else .64,.38,h-.25,h-.06,glow,.2475 if solar else .247)
    box(arm,0,.62 if pedestrian else .72,.46,h-.06,h+.08,steel)
    return x+arm*dx,ground(x,z)+h-.25,z+arm*dz,h if 'sodium' in kind else -h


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
