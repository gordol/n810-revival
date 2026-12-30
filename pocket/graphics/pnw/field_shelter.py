"""Retained fieldwork geometry. One tile for the nearby sites, no survey writes."""
from array import array
import math
import random

from pnw.fieldcraft import BED,RACK,SHELTER,STUMP,region
from pnw.world_edits import Edit


def draw(o,ground,face,site,book):
    rng=random.Random(round(o.x*100)^round(o.z*100))
    def point(u,v,h=0):
        x,z=o.point(u,v)
        return x,ground(x,z)+h,z
    quad,log=woodwork(face,rng)
    if site.yard:
        from pnw.yard_mesh import draw_yard
        draw_yard(site,book,ground,quad,log,face)
    if site.flags&SHELTER and not (site.yard and site.yard.stage):
        # Sloping split-log windbreak backed with bark. Bed raised off the duff.
        for side in (-1,1):
            x=1.28*side
            log(point(x,-.68,-.1),point(x,-.68,1.92),.082,.68)
            log(point(x,.98,-.1),point(x,-.68,1.76),.08,.66)
            for i in range(5):
                log(point(x,-.68,1.67-i*.09),point(x+.07*side,-.68,1.79-i*.09),.025,1,(.72,.57,.31))
        log(point(-1.55,-.68,1.72),point(1.55,-.68,1.72),.084)
        for i in range(11):
            x=(i-5)*.262
            log(point(x,1.17,.04),point(x,-.94,1.92+rng.uniform(-.03,.03)),.056,.75)
        # Overlapping bark shingles with frayed ends, staggered seams and
        # downhill overhang. Individual courses follow the grade at the feet.
        for j in range(7):
            for i in range(15):
                x=-1.57+.212*i+.09*(j%2)
                back=1.25-.33*j
                front=back-.45+rng.uniform(-.04,.04)
                def shingle(u,z,lift):
                    return point(u,z,(1.17-z)*.89+.17+.013*j+lift)
                shade=rng.uniform(.59,1.)
                quad(shingle(x,back,0),shingle(x+.225,back,-.016),
                     shingle(x+.225,front,.012),shingle(x,front,.02),
                     (.33*shade,.255*shade,.153*shade))
        for side in (-1,1):
            log(point(1.28*side,-.68,1.18),point(.81*side,-.68,1.7),.05)
        for i in range(7):
            z=-.58+i*.148
            log(point(-1.13,z,.13),point(1.13,z,.13),.081)
        # A single quilt with ridged seams and a rolled headrest.
        for i in range(16):
            x=(i-8)*.119
            tone=(.74,.34,.105) if i in (0,15) else (.125,.29+.04*(i%2),.25)
            quad(point(x,-.65,.24),point(x+.12,-.65,.24),
                 point(x+.12,.31,.26),point(x,.31,.26),tone)
            log(point(x,-.64,.24),point(x,.3,.26),.009,1.,(.13,.21,.19))
        log(point(-.87,-.55,.35),point(-.87,.19,.35),.116,1,(.63,.45,.23))
    elif not site.flags&SHELTER:
        for side in (-1,1):
            log(point(side,0,-.08),point(side,0,.62),.038)
            log(point(side,0,.52),point(side,0,.59),.048,1,(.94,.39,.06))
    if site.flags&RACK:
        for x in (-2.3,-1.43):
            for z in (-1.99,-1.48):
                log(point(x,z,-.05),point(x,z,.98),.037)
        for i in range(5):
            z=-2+i*.13
            log(point(-2.36,z,.24),point(-1.37,z,.24),.055)
        if site.stacked:
            for i in range(14):
                x=-2.17+.15*(i%5)
                y=.37+.14*(i//5)
                log(point(x,-1.38,y),point(x,-2.13,y),.082)
    if site.flags&BED:
        for i in range(8):
            x=1.37+.127*i
            for j in range(10):
                z=-2.28+j*.16
                shade=rng.uniform(.65,1.)*(.63 if site.plot and site.plot.wet else 1.)
                quad(*(point(x+u,z+v,.056+.023*((i+int(bool(u)))%2))
                       for u,v in ((0,0),(.127,0),(.127,.16),(0,.16))),(.25*shade,.134*shade,.068*shade))
        for x in (1.37,2.39):log(point(x,-2.32,.07),point(x,-.65,.07),.067)
        for z in (-2.29,-.68):log(point(1.35,z,.07),point(2.42,z,.07),.067)
        if site.plot and site.plot.crop:
            from pnw.kitchen_garden import plants
            plants(site.plot,point,quad,log,rng)
        if site.sow:
            for i in range(6):
                x,z=1.61+.51*(i%2),-2.+.51*(i//2)
                h=.21+min(book.day-site.sow,2)*.23
                log(point(x,z),point(x,z,h),.018,.4,(.21,.39,.09))
                for j in range(8):
                    a=j*2.4
                    u,v=.21*math.cos(a),.21*math.sin(a)
                    y=h*(.48+j*.065)
                    quad(point(x,z,y),point(x+u*.5-v*.28,z+v*.5+u*.28,y+.06),
                         point(x+u,z+v,y+.04),point(x+u*.5+v*.28,z+v*.5-u*.28,y+.05),(.19,.42,.085))
                    if j<3 and book.day-site.sow>=2:
                        log(point(x+u*.4,z+v*.4,y-.045),point(x+u*.4,z+v*.4,y+.023),.05,.78,(.84,.125,.04))
    if site.planted or site.flags&STUMP:
        x,z=2.02,.56
        height=(.48,1.15,2.,3.7)[min(3,book.day-site.planted)] if site.planted else .21
        log(point(x,z,-.08),point(x,z,height),.033+height*.027 if site.planted else .135,.11 if site.planted else .9)
        if site.planted:
            for j in range(48):
                t=(j+12)/61.
                angle=j*2.4
                r=(1-t)*height*rng.uniform(.16,.29)
                dx,dz=r*math.cos(angle),r*math.sin(angle)
                y=height*t
                for side in (-1,1):
                    quad(point(x,z,y),point(x+dx*.61-side*dz*.24,z+dz*.61+side*dx*.24,y-r*.26),
                         point(x+dx,z+dz,y-.04*r),point(x+.53*dx,z+.53*dz,y+.13*r),
                         (.103,.22+.13*t,.116))
    if site!=book.camp:return
    if book.meal:
        for i in range(12):
            a=i*math.tau/12
            x,z=.38*math.sin(a),-2+.38*math.cos(a)
            log(point(x,z,-.07),point(x,z,.13+rng.uniform(-.035,.035)),.13,.79,(.34,.31,.28))
        for side in (-1,1):
            log(point(-.25,-2+side*.13,.09),point(.25,-2-side*.13,.15),.067)
            def flame(t,h):return point(t,-2+t*side,h)
            quad(flame(-.26,.13),flame(.26,.13),flame(.26,.7),flame(-.26,.7),(.84,.23,.04),.297)
        for i in (-1,1):
            log(point(.27*i,-1.58,.01),point(.27*i,-1.58,.21),.084,1.33,(.23,.44,.45))
    if book.proof in (4,5):return
    # Both signs are oriented along the transect, including on sloping ground.
    o=Edit('camp',*book.point(0),book.bearing)
    for j in range(8):
        x,z=.11*(-1)**j,8+.35*j
        for side in (-1,1):
            u=x+.024*side
            quad(point(u-.018,z,.018),point(u+.018,z,.018),point(u+.016,z+.097,.018),
                 point(u-.006,z+.103,.018),(.11,.07,.039))
        if book.species():
            for i in range(5):
                u=x+(i-2)*.029
                face((point(u,z+.097,.02),point(u+.025,z+.1,.02),point(u+.012,z+.14,.02)),(.12,.08,.04),0.)
    for i in range(9):
        x,z=rng.uniform(.25,.7),rng.uniform(19.6,20.45)
        if book.species()==0:log(point(x,z),point(x+.058,z,.29),.013,.5,(.32,.46,.12))
        elif book.species()==1:log(point(x,z,-.04),point(x,z,.086),.11,.73,(.32,.31,.29))
        else:log(point(x,z),point(x+.1,z,.067),.038,.35)


def tile(v,x,z,origin):
    from pnw.regional_scenery import FlightTile,mesh_writer
    book=v.career.fieldbook
    area=region(v)
    key=(area,int(x//64),int(z//64),v.elevation,book.revision)
    if key==book.key:return book.tile
    data=array('f')
    opaque=mesh_writer(data)
    def face(points,color,material):
        if isinstance(color[0],tuple):
            for p,c in zip(points,color):data.extend((*p,*c,material))
        elif material==.297:
            for p,uv in zip(points,((0,0),(1,0),(1,1),(0,0),(1,1),(0,1))):
                data.extend((*p,*uv,0.,material))
        else:opaque(points,color,material)
    def ground(a,b):return v.terrain_height(a,b)-origin.y
    for site in book.sites:
        if site.area==area and site.distance((x,z))<220:
            draw(site.frame,ground,face,site,book)
    book.tile=FlightTile(memoryview(data)) if data else None
    book.key=key
    return book.tile


def woodwork(face,rng):
    def quad(a,b,c,d,color,material=0.):
        face((a,b,c,a,c,d),color,material)
    def log(a,b,radius,taper=1.,color=(.39,.22,.105),sides=7):
        # Two perpendicular unit vectors normal to the pole.
        x,y,z=(q-p for p,q in zip(a,b))
        length=math.hypot(x,y,z)
        if length<.001:return
        t=math.atan2(x,z)
        u=(math.cos(t),0.,-math.sin(t))
        v=(-y*math.sin(t)/length,math.hypot(x,z)/length,-y*math.cos(t)/length)
        timber=radius>=.035 and color[0]>1.25*color[2]
        mat=(.475 if abs(y)>length*.7 else .474) if timber else 0.
        for k in range(sides+1):
            angle=k*math.tau/sides
            offset=[radius*(c*math.cos(angle)+s*math.sin(angle)) for c,s in zip(u,v)]
            p=tuple(l+d for l,d in zip(a,offset))
            q=tuple(l+d*taper for l,d in zip(b,offset))
            if k:
                shade=.79+.19*math.sin(angle)+rng.uniform(-.05,.05)
                quad(last,p,q,end,tuple(n*shade for n in color),mat)
                cap=(.555,.37,.197) if timber else tuple(.82*c for c in color)
                face((end,q,b),cap,0.)
                face((p,last,a),cap,0.)
                if timber and radius>=.085 and length>.25:
                    # Irregular growth rings on the exposed end grain.
                    for center,edge,nxt,sign in ((a,last,p,-1),(b,q,end,1)):
                        def at(vertex,f):
                            return tuple(c+f*(e-c)+sign*.001*l/length
                                         for c,e,l in zip(center,vertex,(x,y,z)))
                        for f in (.31,.56,.82):
                            quad(at(edge,f),at(nxt,f),at(nxt,f+.047),at(edge,f+.047),(.41,.245,.12))
            last,end=p,q

    return quad,log
