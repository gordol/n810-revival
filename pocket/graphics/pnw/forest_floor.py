"""Folded and toothed foliage for the near field of the walking camera."""
import math
from geometry import Vec


def blade(base,angle,length,width,rise,color,face,serrated=False,steps=7):
    """Taper both ends around a raised midrib and a recurved tip."""
    u,v=math.cos(angle),math.sin(angle)
    old=None
    if serrated:steps=12
    for i in range(steps+1):
        t=i/steps
        profile=math.sin(math.pi*t)**.78
        half=width*profile*(.85 if serrated and i%2 else 1.)
        y=base.y+rise*t+length*.17*math.sin(math.pi*t)
        x,z=base.x+length*u*t,base.z+length*v*t
        row=(Vec(x-v*half,y,z+u*half),Vec(x,y+width*.24*profile,z),Vec(x+v*half,y,z-u*half))
        if old:
            for j,tone in enumerate((color,tuple(c*.86 for c in color))):
                if i>1:face(old[j],row[j],old[j+1],tone)
                if i<steps:face(old[j+1],row[j],row[j+1],tone)
        old=row


def ribbon(rows,tone,face,material):
    """Preserve UVs across a folded shoot in the existing seven-float vertex."""
    previous=None
    for left,right,t in rows:
        m=material+.008*t
        if previous:
            a,b,old=previous
            face(a,b,left,tone,(old,old,m),across=(0,1,0))
            face(left,b,right,tone,(m,old,m),across=(0,1,1))
        previous=left,right,m


def fern(x,z,y,size,face,rng,compact=False):
    """Sword fern. More upright inner fronds unfurl over drooping outer ones."""
    arms=rng.randint(8,12) if compact else rng.randint(14,19)
    rotation=rng.uniform(0,math.tau)
    steps=5 if compact else 8
    for arm in range(arms):
        a=rotation+arm*2.4+rng.uniform(-.17,.17)
        u,v=math.cos(a),math.sin(a)
        age=arm/arms
        length=size*rng.uniform(.72,1.12)
        lean=.36+.59*age
        bend=rng.uniform(.16,.45)*length
        rows=[]
        for i in range(steps+1):
            t=i/steps
            reach=length*lean*t*(.67+.33*t)
            rise=length*(.70-.62*age)*t+bend*math.sin(t*math.pi)
            half=length*(.092+.027*math.sin(t*math.pi))
            roll=half*.42*math.sin(2*a+t*3.)
            rows.append((*[Vec(x+u*reach-v*w*half,y+rise+roll*w,z+v*reach+u*w*half)
                           for w in (-1,1)],t))
        ribbon(rows,(0,rng.uniform(88,140),50),face,.141)


def moss_fringe(p,angle,length,width,face):
    """Ribbon of hanging moss with a small sag and a free end."""
    u,v=math.cos(angle)*width*.5,math.sin(angle)*width*.5
    rows=[]
    for t in (0.,.4,1.):
        x=p.x+length*.09*math.sin(t*4.)
        z=p.z+length*.07*t
        rows.append((Vec(x-u,p.y-t*length,z-v),Vec(x+u,p.y-t*length,z+v),t))
    ribbon(rows,(0,134,60),face,.151)


def broadleaf_clump(x,y,z,height,color,face,rng):
    """Branching understory with offset, folded leaves of different ages."""
    for _ in range(rng.randint(3,6)):
        heading=rng.uniform(0,math.tau)
        u,v=math.cos(heading),math.sin(heading)
        reach=height*rng.uniform(.45,1.)
        tip=Vec(x+u*reach,y+height*rng.uniform(.65,1.25),z+v*reach)
        face(Vec(x-.012,y,z),Vec(x+.012,y,z),tip,(106,89,60))
        for i in range(1,6):
            t=i/6
            base=Vec(x+(tip.x-x)*t,y+(tip.y-y)*t,z+(tip.z-z)*t)
            a=heading+(-1 if i%2 else 1)*rng.uniform(.65,1.65)
            dx,dz=math.cos(a),math.sin(a)
            length=rng.uniform(.085,.17)
            mid=Vec(base.x+.52*length*dx,base.y+.19*length,base.z+.52*length*dz)
            end=Vec(base.x+length*dx,base.y+.08*length,base.z+length*dz)
            for side in (-1,1):
                width=side*.21*length
                edge=Vec(mid.x-dz*width,mid.y-.05*length,mid.z+dx*width)
                face(base,mid,edge,color)
                face(mid,end,edge,color)


def snag(x,y,z,height,face):
    """A broken snag with a sloped crown and one level landing spot."""
    sides=9
    rings=[]
    for dy,radius in ((-.07,.30),(.19,.21),(height*.65,.13),(height,.10)):
        rings.append([Vec(x+radius*math.cos(a*math.tau/sides),y+dy+(0 if dy!=height or a<4 else .12),
                          z+radius*math.sin(a*math.tau/sides)) for a in range(sides)])
    for lower,upper in zip(rings,rings[1:]):
        for i,p in enumerate(lower):
            j=(i+1)%sides
            color=(98+i%3*10,87+i%3*9,70+i%3*5)
            face(p,upper[i],lower[j],color)
            face(upper[i],upper[j],lower[j],color)
    for i,p in enumerate(rings[-1]):face(p,Vec(x,y+height,z),rings[-1][i-1],(162,138,100))


def nurse_log(x,z,u,v,height,face,rng):
    """Rotten wood, a broken end and a moss bed over the dorsal bark."""
    length=rng.uniform(4.2,5.7)
    radius=rng.uniform(.30,.47)
    low=height(x-u*length/2,z-v*length/2)
    high=height(x+u*length/2,z+v*length/2)
    def point(t,angle,r):
        along=(t-.5)*length
        across=r*math.cos(angle)
        return Vec(x+along*u-across*v,low+(high-low)*t+radius*.51+r*math.sin(angle),
                   z+along*v+across*u)
    sides=14
    rims=[]
    for k in range(6):
        rim=[]
        for j in range(sides):
            angle=math.tau*j/sides
            t=k/5+rng.uniform(-.045,.045)*(1 if k in (0,5) else .3)
            r=radius*(1.12-.27*t)*rng.uniform(.93,1.05)
            rim.append(point(t,angle,r))
        rims.append(rim)
    for a,b in zip(rims,rims[1:]):
        for j,p in enumerate(a):
            nxt=(j+1)%sides
            # Encode upper-surface exposure continuously so the moss can
            # break up along the grain without following triangle edges.
            m=.030+.009*math.sin(j*math.tau/sides)
            n=.030+.009*math.sin(nxt*math.tau/sides)
            tone=(100,72,49)
            face(p,b[j],a[nxt],tone,(m,m,n))
            face(a[nxt],b[j],b[nxt],tone,(n,m,n))
    for t,rim in ((0,rims[0]),(1,rims[-1])):
        core=point(t+(.035 if not t else -.035),0,0)
        for j,p in enumerate(rim):
            face(p,rim[j-1],core,(135+7*(j%3),89+4*(j%3),52))
    for t in (.23,.49,.78):
        base=point(t,math.pi/2,radius*(1.12-.27*t))
        h=rng.uniform(.33,.84)
        peak=Vec(base.x+.03,base.y+h,base.z)
        face(Vec(base.x-.018,base.y,base.z),Vec(base.x+.018,base.y,base.z),peak,(118,83,53))
        for j in range(16):
            f=.15+.048*j
            angle=j*2.4+rng.uniform(-.21,.21)
            dx,dz=math.cos(angle),math.sin(angle)
            reach=h*(1-f)*rng.uniform(.31,.55)
            root=Vec(base.x,base.y+h*f,base.z)
            tip=Vec(root.x+reach*dx,root.y+.11*reach,root.z+reach*dz)
            for side in (-1,1):
                edge=Vec(root.x+(.53*dx-side*.21*dz)*reach,root.y-.10*reach,
                         root.z+(.53*dz+side*.21*dx)*reach)
                face(root,edge,tip,(56+18*f,106+29*f,68))


def spruce_sprays(x,y,z,h,t,angle,needles,face,rng,crown_base,breadth):
    """Two orders of lateral growth, with smaller forks toward the bough tip."""
    shoots=rng.randint(5,8)
    for j in range(shoots):
        a=angle+(j+rng.uniform(-.38,.38))*math.tau/shoots
        u,v=math.cos(a),math.sin(a)
        reach=h*breadth*(.24-.19*t)*rng.uniform(.78,1.18)
        level=y+h*(crown_base+.10+(.86-crown_base)*t)
        # All three forks sit on this descending woody rib.
        start=Vec(x,level,z)
        end=Vec(x+.8*reach*u,level-.224*reach,z+.8*reach*v)
        # A tapered rib stays visible edge-on. The final section sits
        # inside the forks, each of which starts on its centreline.
        radius=min(.084,reach*.023)
        rim=[Vec(x-radius*v*c,level+radius*s,z+radius*u*c)
             for c,s in ((1,0),(0,1),(-1,0),(0,-1))]
        for i,p in enumerate(rim):face(rim[i-1],p,end,(112,86,57),.111)
        for k in range(3):
            f=.24+.25*k
            root=Vec(x+reach*f*u,level-reach*.28*f,z+reach*f*v)
            for side in (-1,1):
                direction=a+side*rng.uniform(.56,.98)
                dx,dz=math.cos(direction),math.sin(direction)
                length=reach*(.60-.39*f)*rng.uniform(.83,1.13)
                tip=Vec(root.x+dx*length,root.y-.16*length,root.z+dz*length)
                mid=Vec(root.x+.47*dx*length,root.y-.22*length,root.z+.47*dz*length)
                for fork in (-1,1):
                    width=fork*.22*length
                    edge=Vec(mid.x-width*dz,mid.y-.12*length,mid.z+width*dx)
                    tone=tuple(c*(.87+.12*f+.06*fork) for c in needles)
                    side=.5+.5*fork
                    face(root,mid,edge,tone,(.113,.1155,.1155),across=(.5,.5,side))
                    face(mid,tip,edge,tone,(.1155,.118,.1155),across=(.5,.5,side))


def trail_cover(stops,height,wet,face):
    """Low-cost beds of grass and fern fronds along both sides of the walk."""
    import random
    rng=random.Random(4815)
    for (x,z),(ex,ez) in zip(stops,stops[1:]):
        length=math.hypot(ex-x,ez-z)
        u,v=(ex-x)/length,(ez-z)/length
        for _ in range(round(length*1.8)):
            t=rng.uniform(0,length)
            offset=rng.choice((-1,1))*rng.uniform(1.5,10.)
            cx,cz=x+t*u-offset*v,z+t*v+offset*u
            fern_bed=rng.random()<.30
            size=rng.uniform(.24,.64) if fern_bed else rng.uniform(.16,.40)
            green=rng.randrange(88,130)
            for _ in range(rng.randint(4,11)):
                px,pz=cx+rng.gauss(0,1.1),cz+rng.gauss(0,1.1)
                if wet(px,pz):continue
                y=height(px,pz)-.025
                base=Vec(px,y,pz)
                for _ in range(rng.randint(3,6)):
                    angle=rng.uniform(0,math.tau)
                    dx,dz=math.cos(angle),math.sin(angle)
                    h=size*rng.uniform(.65,1.2)
                    reach=h*(1.1 if fern_bed else .52)
                    mid=Vec(px+.5*reach*dx,y+h*.76,pz+.5*reach*dz)
                    tip=Vec(px+reach*dx,y+h*(.6 if fern_bed else 1.),pz+reach*dz)
                    width=h*(.19 if fern_bed else .035)
                    left=Vec(mid.x-width*dz,mid.y-.04*h,mid.z+width*dx)
                    right=Vec(mid.x+width*dz,mid.y-.04*h,mid.z-width*dx)
                    if fern_bed:
                        tone=(0,green,62)
                        face(base,left,right,tone,(.141,.145,.145),across=(.5,0,1))
                        face(left,tip,right,tone,(.145,.149,.145),across=(0,.5,1))
                    else:
                        face(base,left,mid,(green*.74,green,51))
                        face(left,tip,mid,(green*.82,green+8,56))


def rain_grove(height,face,sites):
    """Moss-draped hardwoods below the conifers of a temperate rain forest."""
    from pnw.river_camp import limb
    import random
    rng=random.Random(783)
    for x,z,h in sites:
        y=height(x,z)
        slant=rng.uniform(-.16,.16)
        radius=.037*h
        def axis(t):
            return Vec(x+t*h*slant+.24*math.sin(t*6),y+t*h,z+.45*math.sin(t*7))
        limb(face,[(*axis(t),radius*r) for t,r in
                   ((-.05,1.67),(.03,1.25),(.17,.89),(.36,.72),(.67,.42),(.98,.09))],rng,14,True)
        for j in range(15):
            level=.21+j*.047
            a=j*2.4+rng.uniform(-.36,.36)
            u,v=math.cos(a),math.sin(a)
            reach=h*rng.uniform(.25,.49)*(1.-.63*level)
            root=axis(level)
            tilt=rng.uniform(.12,.65)
            path=[]
            for k in range(8):
                t=k/7
                curve=reach*(.14*math.sin(4*t)+.07*math.sin(8*t))
                point=Vec(root.x+t*u*reach-v*curve,
                          root.y+reach*(.14*math.sin(5*t)+tilt*t+t*t*.24),
                          root.z+t*v*reach+u*curve)
                width=.044*reach*(1.-.93*t)
                path.append((*point,width))
                if not k:continue
                for _ in range(rng.randint(1,3)):
                    length=min(point.y-y-1.9,rng.uniform(.11,.49)*reach)
                    if length>.12:
                        moss_fringe(point,a+rng.uniform(-.93,.93),length,rng.uniform(.28,.64)*reach,face)
                if k<3:continue
                # Fans of smaller branches form an irregular, porous roof.
                for side in (-1,1):
                    angle=a+side*rng.uniform(.45,1.24)
                    dx,dz=math.cos(angle),math.sin(angle)
                    size=reach*rng.uniform(.39,.71)
                    tip=Vec(point.x+dx*size,point.y+size*rng.uniform(-.22,.32),point.z+dz*size)
                    mid=Vec(.5*(point.x+tip.x),.5*(point.y+tip.y)+.15,.5*(point.z+tip.z))
                    tone=(0,rng.uniform(75,128),42)
                    for sign in (-1,1):
                        edge=Vec(mid.x-sign*dz*size*.48,mid.y-.22,mid.z+sign*dx*size*.48)
                        face(point,edge,mid,tone,(.113,.1155,.1155),across=(.5,.5+sign*.5,.5))
                        face(mid,edge,tip,tone,(.1155,.1155,.118),across=(.5,.5+sign*.5,.5))
            limb(face,path,rng,7)
        for _ in range(8):
            a=rng.random()*math.tau
            px,pz=x+math.cos(a)*1.3,z+math.sin(a)*1.3
            fern(px,pz,height(px,pz),rng.uniform(.4,1.1),face,rng,compact=True)
