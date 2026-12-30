"""Illustrative campsite, campfire legend and water-worn river stones."""
import math
import random
from geometry import Vec

CAMP=(-6.,15.)
RING=(CAMP[0],CAMP[1]+2.5)
LEGEND=(-11.,29.)
OVERLOOK=(516.,544.,596.,537.)


def ellipsoid(face,x,y,z,rx,ry,rz,color,material=0.,lean=0.):
    count=10
    rings=[]
    for j in range(6):
        lat=-math.pi/2+j*math.pi/5
        rings.append([Vec(x+rx*math.cos(lat)*math.cos(i*math.tau/count)+lean*math.sin(lat),
                          y+ry*math.sin(lat),z+rz*math.cos(lat)*math.sin(i*math.tau/count))
                      for i in range(count)])
    for j,(a,b) in enumerate(zip(rings,rings[1:])):
        for i in range(count):
            k=(i+1)%count
            if j:face(a[i],b[i],a[k],color,material)
            if j<4:face(a[k],b[i],b[k],color,material)


def campsite(height,face):
    x,z=CAMP
    def foot(dx,dz):return Vec(x+dx,height(x+dx,z+dz)+.02,z+dz)
    # Bent flysheet with stitched hems, arched doorway and two hoop poles.
    # Each hoop follows the grade under both of its feet.
    def seam(a,b,thickness,tone):
        # Thin triangular tubing around the fly and guy lines.
        from geometry import cross,unit,sub
        d=unit(sub(b,a))
        u=unit(cross(d,Vec(0,0,1)))
        v=cross(d,u)
        for k in range(4):
            t=k*math.tau/3
            offset=[thickness*(i*math.sin(t)+j*math.cos(t)) for i,j in zip(u,v)]
            c,e=(Vec(*(i+j for i,j in zip(p,offset))) for p in (a,b))
            if k:
                face(prev,c,end,tone,.57)
                face(c,e,end,tone,.57)
            prev,end=c,e
    last=None
    for j in range(9):
        depth=(j-4)/4
        row=[]
        for i in range(17):
            angle=math.pi*i/16
            t=math.sin(angle)
            p=foot(1.18*math.cos(angle)*(1.-.13*depth**4),depth*1.48)
            row.append(Vec(p.x,p.y+1.52*t*(1.-.26*depth**4),p.z))
        if last:
            for i in range(16):
                color=(50,62,53) if i in (0,15) else (200,121,50) if 4<=i<12 else (145,65,32)
                face(row[i],last[i],row[i+1],color,.57)
                face(last[i],last[i+1],row[i+1],color,.57)
        if j in (1,7):
            for a,b in zip(row,row[1:]):
                seam(a,b,.022,(62,58,49))
            for i in (4,12):
                p=row[i]
                peg=foot(math.copysign(1.96,p.x-x),depth*1.89)
                seam(p,peg,.006,(227,183,96))
                seam(peg,Vec(peg.x+.06,peg.y+.14,peg.z),.015,(123,137,146))
        if j in (0,8):
            inside=[]
            for i,p in enumerate(row):
                u=(p.x-x)*.64
                q=foot(u,depth*1.5)
                inside.append(Vec(q.x,q.y+.12+(p.y-q.y)*.74,q.z))
            for i,(a,b) in enumerate(zip(row,row[1:])):
                c,d=inside[i:i+2]
                face(a,b,c,(199,106,53),.57)
                face(b,d,c,(185,94,43),.57)
                seam(c,d,.018,(52,53,47))
                face(c,d,foot(0,depth*1.50),(51,63,62),.57)
            seam(inside[0],inside[-1],.019,(54,50,43))
            seam(inside[8],foot(.001,depth*1.505),.013,(127,135,128))
            for p in (inside[0],inside[-1]):
                face(p,foot(0,depth*1.50),foot(p.x-x,depth*1.48),(40,50,46),.57)
        last=row
    # Stove, enamel pot and bail beside the dry bag.
    p=foot(-1.51,1.07)
    for y0,y1,r,tone in ((0.,.15,.103,(158,56,39)),(.15,.21,.052,(70,73,75)),
                         (.21,.37,.149,(78,121,127)),(.37,.387,.157,(219,216,194)),
                         (.387,.398,.152,(115,131,133)),(.398,.425,.036,(30,31,27))):
        top=Vec(p.x,p.y+y1,p.z)
        for i in range(17):
            a=i*math.tau/16
            l,h=(Vec(p.x+r*math.cos(a),p.y+dy,p.z+r*math.sin(a)) for dy in (y0,y1))
            if i:
                face(bot,cap,l,tone,.57)
                face(l,cap,h,tone,.57)
                face(cap,top,h,tone,.57)
            bot,cap=l,h
    for i in range(13):
        a=i*math.pi/12
        h=Vec(p.x+.156*math.cos(a),p.y+.318+.18*math.sin(a),p.z)
        if i:seam(last,h,.007,(169,164,160))
        last=h
    # Bedroll and a pack on the dry side of the tent.
    for dx,dz,dy,rx,ry,rz,tone in (
            (1.46,-.1,.32,.21,.34,.24,(62,87,85)),
            (1.46,-.1,.64,.23,.10,.33,(116,133,97)),
            (1.63,-.1,.29,.10,.18,.16,(68,95,93)),
            (1.53,.5,.14,.16,.15,.33,(172,78,38))):
        p=foot(dx,dz)
        ellipsoid(face,p.x,p.y+dy,p.z,rx,ry,rz,tone,.57)

    x,z=LEGEND
    y=height(x,z)
    # A heavy brow, sloping shoulders and long forearms read in silhouette.
    def coat(dx,dy,dz,w,h,d,tone,lean=0.):
        ellipsoid(face,x+dx,y+dy,z+dz,w,h,d,tone,.59,lean)
    fur=(69,46,35)
    mantle=(93,65,46)
    skin=(49,35,31)
    coat(0,1.08,0,.39,.45,.27,fur)
    coat(0,1.52,0,.52,.54,.33,mantle)
    coat(0,1.46,-.14,.40,.43,.22,fur)
    coat(0,1.95,.04,.31,.39,.29,mantle)
    coat(0,2.02,-.17,.22,.26,.17,skin)
    coat(0,1.94,-.31,.14,.11,.075,(91,65,50))
    coat(0,2.,-.38,.085,.047,.035,skin)
    for side in (-1,1):
        stride=.12*side
        coat(side*.21,.52,stride,.19,.51,.21,fur,-.04*side)
        coat(side*.22,.09,stride-.09,.16,.095,.27,skin)
        coat(side*.48,1.48,0,.19,.42,.22,mantle,-side*.105)
        coat(side*.59,.99,-stride,.14,.34,.16,fur,side*.035)
        coat(side*.55,.69,-stride,.12,.16,.11,skin)
        coat(side*.10,2.12,-.31,.13,.055,.065,fur,side*.025)
        coat(side*.084,2.067,-.332,.031,.018,.013,(161,114,68))
        for i in range(5):
            coat(side*(.30+i*.063),1.63-i*.045,-.18,.058,.21,.052,
                 (106-i*5,75-i*4,52-i*3),-side*.07)


def river_stones(channel,face,height):
    rng=random.Random(4821)
    for r in channel.rows[4::13]:
        for _ in range(3):
            side=rng.uniform(-5.4,5.4)
            x,z=r.x+side*r.nx,r.z+side*r.nz
            scale=rng.uniform(.24,.88)
            gray=rng.randrange(68,115)
            ellipsoid(face,x,r.stage-.14,z,scale,.44*scale,.72*scale,(gray,gray+4,gray+1))
    from pnw.river_channel import TROUT_POOL
    cx,cz=TROUT_POOL
    for _ in range(52):
        x,z=cx+rng.uniform(-5,5),cz+rng.uniform(-8,8)
        level=channel.water_height(x,z)
        ground=height(x,z)
        if level is None or level-ground<.25:continue
        r=rng.uniform(.08,.31)
        grey=rng.randrange(86,158)
        ellipsoid(face,x,ground,z,r,r*.48,r*.73,(grey,grey-3,grey-10))

# Loose material at the practice camp. A set of each makes one campsite.
SUPPLIES=(('stones',-4.,9.),('sticks',-10.,14.),('log',-7.,22.))

def camp_materials(height,face):
    def stones(x,z,material):
        for dx,dz in ((-.22,0.),(.1,-.19),(.18,.13)):
            ellipsoid(face,x+dx,height(x+dx,z+dz)+.08,z+dz,.21,.14,.17,(133,130,117),material)
    def wood(x,z,length,radius,material):
        rings=[]
        for side in (-1,1):
            cx=x+side*length/2
            rings.append([Vec(cx,height(cx,z)+radius*(1+math.sin(i*math.tau/8)),
                              z+radius*math.cos(i*math.tau/8)) for i in range(8)])
        for i in range(8):
            j=(i+1)%8
            a,b=rings
            face(a[i],b[i],a[j],(84,63,46),material)
            face(b[i],b[j],a[j],(102,76,51),material)
            if 0<i<7:
                for ring in rings:face(ring[0],ring[i],ring[j],(158,123,80),material)
    for i,(name,x,z) in enumerate(SUPPLIES):
        material=.60+.01*i
        if name=='stones':stones(x,z,material)
        elif name=='sticks':
            for j in range(4):wood(x+j*.15,z+j*.11,1.1-.08*j,.045,material)
        else:wood(x,z,1.65,.18,material)
    x,z=CAMP
    wood(x+1.7,z+2.,2.1,.23,.63)
    wood(x,z+2.4,.78,.084,.63)
    wood(x,z+2.6,.73,.072,.63)
    # Red carries height above the embers for the flame shader.
    rng=random.Random(781)
    for i in range(13):
        angle=i*2.4
        r=.25*math.sqrt(i/13)
        u,w=x+r*math.cos(angle),z+2.5+r*math.sin(angle)
        y=height(u,w)+.085
        h=rng.uniform(.37,.66)-r
        phase=rng.uniform(0,math.tau)
        for k in range(5):
            t=k/5
            radius=.084*(1.-t*t)
            ring=[Vec(u+.075*math.sin(phase+t*7)*t+radius*math.cos(a),y+t*h,
                      w+.043*t+radius*math.sin(a)) for a in (j*math.tau/5 for j in range(5))]
            if k:
                for j in range(5):
                    face(last[j-1],ring[j-1],ring[j],(0,0,0),.58,across=(t-.2,t,t))
                    face(last[j-1],ring[j],last[j],(0,0,0),.58,across=(t-.2,t,t-.2))
            last=ring
        for j in range(5):face(last[j-1],last[j],Vec(u+.065,y+h,w),(0,0,0),.58,across=(.8,.8,1.))
    for i in range(7):
        a=i*math.tau/7
        px,pz=x+.55*math.cos(a),z+2.5+.55*math.sin(a)
        shade=rng.uniform(.55,.91)
        ellipsoid(face,px,height(px,pz)+.065,pz,rng.uniform(.18,.245),rng.uniform(.103,.16),.19,
                  (117*shade,116*shade,104*shade),.63)


def octopus_perch(sites):
    """Pick an actual tree on the dry side of the berry trail."""
    trees=((x,z) for kind,x,z in sites if kind=='douglas_fir' and x<0)
    return min(trees,key=lambda p:math.dist(p,(-22.,30.)),default=None)


HOH_PERCH=(-4.2,12.)


TREE_OCTOPUS='Tree octopus'


def perch_subject(v):
    x,z=perch_tip(*v.perch)
    return TREE_OCTOPUS,x,v.terrain_height(*v.perch)+2.18,z,.45


def perch_tip(x,z):
    # The valley site is the trunk centre. In the Hoh the site marks
    # the clearing in front of it. Both boughs grow toward the trail.
    return (x+1.08,z) if (x,z)==HOH_PERCH else (x+1.32,z-1.28)


def arm_point(pair,side,t):
    """Arm centre relative to the limb. Two pairs brace, one regrips, one explores."""
    if pair==3:
        bend=max(0.,(t-.57)/.43)*4.6
        return Vec(.09+.22*math.sin(2.2*t)+.06*t,
                   .23+.06*math.sin(5*t)-.6*t*t+.15*(1.-math.cos(bend)),
                   side*(.10+.51*math.sin(1.55*t)+.085*math.sin(bend)))
    # Follow the limb circumference. Keep one arm of each pair at
    # a different station so the two sides can coil underneath.
    angle=(.23+3.75*t,3.96*t,-.24-3.5*t)[pair]
    radius=.144+.082*(1-t)+.045*math.exp(-9*t)
    run=(.23,.59,.405)[pair]
    return Vec(radius*math.sin(angle),radius*math.cos(angle),
               side*(.057+run*math.sin(1.65*t)+.024*math.sin(t*6+side)))


def arm(face,x,y,z,pair,side,rust):
    from geometry import cross,unit,sub
    axis=Vec(0.,0.,1.)
    previous=None
    for n in range(33):
        t=n/32
        a,b,c=arm_point(pair,side,t)
        center=Vec(x+a,y+b-.27*c,z+c)
        tangent=unit(sub(arm_point(pair,side,t+.001),arm_point(pair,side,t-.001)))
        if not n and abs(tangent.z)>.9:axis=Vec(1.,0.,0.)
        span=unit(cross(tangent,axis))
        axis=unit(cross(span,tangent))
        radius=.009+.079*(1-t)**1.16
        ring=[]
        for k in range(8):
            angle=k*math.pi/4
            u,v=radius*math.cos(angle),radius*math.sin(angle)
            ring.append(Vec(*(p+u*i+v*j for p,i,j in zip(center,axis,span))))
        # The vertex shader reconstructs the pair, side and arc parameter.
        m=.102+.001*(2*pair+int(side>0))+.0008*t
        if previous:
            for j in range(8):
                hue=(247,140,85) if j in (1,2) else rust
                face(previous[j-1],previous[j],ring[j],hue,(last,last,m))
                face(previous[j-1],ring[j],ring[j-1],hue,(last,m,m))
        if pair in (1,3) and n in range(6,23,2):
            # Suckers move with the same ring as the skin.
            p=ring[1]
            ellipsoid(face,p.x,p.y,p.z,radius*.28,radius*.33,radius*.32,(245,190,139),m)
        previous,last=ring,m


def limb(face,nodes,rng,sides=9,trunk=False):
    """Sweep irregular rings along a tapering centreline."""
    from geometry import cross,unit,sub
    centers=[Vec(*p[:3]) for p in nodes]
    ridges=[rng.uniform(.83,1.14) for _ in range(sides)]
    axis=Vec(1,0,0) if trunk else Vec(0,1,0)
    for i,(p,(_,_,_,radius)) in enumerate(zip(centers,nodes)):
        direction=unit(sub(centers[min(i+1,len(nodes)-1)],centers[max(0,i-1)]))
        lateral=unit(cross(direction,axis))
        axis=unit(cross(lateral,direction))
        ring=[]
        for j in range(sides):
            a=math.tau*j/sides
            r=radius*ridges[j]*rng.uniform(.96,1.04)
            u,v=r*math.cos(a),r*math.sin(a)
            ring.append(Vec(*(x+u*f+v*g for x,f,g in zip(p,axis,lateral))))
        if i:
            for j in range(sides):
                l=.80+.14*rng.random()+.16*(ridges[j]-1.)
                bark=tuple(c*l for c in (119,86,61))
                material=.112 if trunk else .111
                face(last[j-1],ring[j-1],ring[j],bark,material)
                face(last[j-1],ring[j],last[j],bark,material)
        last=ring


def tassels(face,rng,p,length):
    """Fine hanging strands of lichen rather than a solid fringe."""
    for i in range(11):
        tip=p
        edge=Vec(p.x+.018,p.y,p.z+.012)
        h=length*rng.uniform(.25,1.)/6
        for k in range(6):
            start=tip
            tip=Vec(start.x+rng.uniform(-.024,.024),start.y-h,start.z+rng.uniform(-.033,.033))
            offset=.017*(1.-k/6.)
            end=Vec(tip.x+offset,tip.y,tip.z+.63*offset)
            light=rng.uniform(.65,1.14)
            moss=(110*light,135*light,59*light)
            face(start,edge,tip,moss,.505)
            face(tip,edge,end,moss,.505)
            edge=end


def sprays(face,rng,base,angle,size):
    """Layered side shoots on a drooping evergreen spray."""
    u,w=math.cos(angle),math.sin(angle)
    end=Vec(base.x+.86*size*u,base.y-.16*size,base.z+.86*size*w)
    limb(face,[(*base,.029*size),(*end,.005*size)],rng,5)
    for i in range(7):
        t=i/7
        p=Vec(*(v+t*(y-v) for v,y in zip(base,end)))
        for side in (-1,1):
            d=angle+side*rng.uniform(.48,1.24)
            length=size*rng.uniform(.64,1.)*(1.-.58*t)
            dx,dz=math.cos(d)*length,math.sin(d)*length
            tip=Vec(p.x+dx,p.y-length*.26,p.z+dz)
            mid=Vec(p.x+.52*dx,p.y-.20*length,p.z+.52*dz)
            hue=rng.uniform(.68,1.21)
            tone=(0,108*hue,65*hue)
            for sign in (-1,1):
                edge=Vec(mid.x-sign*.27*dz,mid.y-.13*length,mid.z+sign*.27*dx)
                across=(.5,.5,.5+.5*sign)
                face(p,mid,edge,tone,(.113,.1155,.1155),across=across)
                face(mid,tip,edge,tone,(.1155,.118,.1155),across=across)


def rainforest_tree(x,y,z,face):
    rng=random.Random(87)
    z+=1.28
    stem=[]
    for h,r in ((-.6,1.13),(.08,.96),(.42,.78),(1.2,.66),(2.5,.55),(4,.51),
                (6,.49),(9,.46),(13,.36),(17,.32),(21,.20),(24,.14),(27,.01)):
        stem.append((x-.038*h+.085*math.sin(h),y+h,z+.019*h,r))
    limb(face,stem,rng,28,True)
    roots=random.Random(18)
    for i in range(8):
        a=i*2.4+roots.uniform(-.22,.22)
        u,w=math.cos(a),math.sin(a)
        length=roots.uniform(1.42,2.56)
        curve=roots.uniform(-.33,.33)
        radius=roots.uniform(.11,.24)
        def root(t,h,r):
            d=.28+(length-.28)*t
            return x+d*u-curve*t*t*w,y+h,z+d*w+curve*t*t*u,r*radius
        limb(face,[root(0,roots.uniform(.62,1.37),.72),root(.26,.32,1.18),
                   root(.55,.085,.82),root(.78,.027,.49),root(1,-.13,.1)],roots,9,True)
    # Broken lower limbs. Old branches droop, live tips turn back up.
    for i in range(7):
        a=2.4*i-.3
        u,w=math.cos(a),math.sin(a)
        h=2.76+.53*i
        length=roots.uniform(.67,1.73)
        tip=Vec(x+length*u,y+h+.14,z+w*length)
        limb(face,[(x-.038*h,y+h,z,.108),(x+.48*u,y+h+.14,z+.48*w,.074),
                   (x+.78*length*u,y+h+.035,z+.78*length*w,.047),(*tip,.014)],roots,7)
        tassels(face,roots,tip,roots.uniform(.26,.86))
        if i%3:sprays(face,roots,tip,a,.43)
    for i in range(36):
        a=i*2.4+1.
        u,w=math.cos(a),math.sin(a)
        h=3.4+i*.61
        b=x-.038*h
        d=z+.019*h
        length=rng.uniform(2.,4.)*(1.-(h/28)**3)
        limb(face,[(b,y+h,d,.16),(b+u*length*.47,y+h+.32,d+w*length*.47,.093),
                   (b+u*length,y+h-.11,d+w*length,.014)],rng,6)
        for f in (.47,.72,1.):
            p=Vec(b+u*length*f,y+h+.32-.43*(f-.47)/.53,d+w*length*f)
            sprays(face,rng,p,a,length*.26)
            if i<5:tassels(face,rng,p,rng.uniform(.45,1.2))


OCTOPUS_SCALE=.54


def tree_octopus(x,y,z,face):
    """A narrow lateral bough emerging from one side of the parent tree."""
    base,z=perch_tip(x,z)
    reach=base-x
    rng=random.Random(8)
    h=y+2.06
    branch=[(x,y+1.48,z+1.28,.205),
            (x+reach*.66,y+1.72,z+.898,.137),
            (base-.11,h-.14,z+.48,.103)]
    for i in range(4,-5,-1):
        d=i*.09
        branch.append((base,h-.27*d,z+d,.075+.041*d))
    branch.extend([(base-.05,h+.18,z-.52,.052),(base-.24,h+.19,z-.83,.036),
                   (base-.30,h+.35,z-1.11,.019),(base-.42,h+.38,z-1.37,.004)])
    limb(face,branch,rng,14)
    for k in (1,2,3,11,12,13,14):
        u,v,w,r=branch[k]
        tassels(face,rng,Vec(u,v,w),rng.uniform(.13,.51))
        for j in range(6):
            ellipsoid(face,u+r*.38,v+r*.82,w+rng.uniform(-r,r),.057,.035,.076,
                      (83,114+rng.uniform(-14,16),47))
    for k in (12,13,14):
        u,v,w,r=branch[k]
        a=rng.uniform(-2.8,-1.)
        tip=Vec(u+math.cos(a)*.32,v+.11,w+math.sin(a)*.32)
        limb(face,[(u,v,w,r*.58),(*tip,.005)],rng,5)
        sprays(face,rng,tip,a,.33)
    def anchored(a,b,c,color,material=0.):
        def place(p):return Vec(base+p.x*OCTOPUS_SCALE,h+p.y*OCTOPUS_SCALE,z+p.z*OCTOPUS_SCALE)
        face(place(a),place(b),place(c),color,material)
    octopus(anchored)


def octopus(face):
    x=y=z=0.
    rust=(181,89,55)
    ellipsoid(face,x-.055,y+.47,z,.219,.31,.228,rust,.1105,lean=-.165)
    ellipsoid(face,x+.06,y+.26,z,.235,.145,.235,rust,.110)
    for sign in (-1,1):
        ellipsoid(face,x+.21,y+.32,z+.143*sign,.087,.088,.086,rust,.110)
        ellipsoid(face,x+.257,y+.33,z+.151*sign,.055,.047,.058,(188,148,81))
        ellipsoid(face,x+.305,y+.33,z+.157*sign,.015,.011,.042,(29,14,23))
        ellipsoid(face,x+.319,y+.356,z+.143*sign,.008,.009,.009,(255,247,202))
        for pair in range(4):arm(face,x,y,z,pair,sign,rust)
