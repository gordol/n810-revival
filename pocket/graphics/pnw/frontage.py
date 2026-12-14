"""Short residential approaches, in the local coordinates of the entrance."""
import math

from pnw.postal import lot_seed,porch_on,verge


def furnish(e,ground,face,blocked,lanes,parking,reserved,*,coarse=False):
    seed=lot_seed(e)
    seed^=seed>>13
    def point(u,d,h=.045):
        x,z=e.point(u,d)
        return x,ground(x,z)+h,z
    def quad(a,b,c,d,tone,mat=0.):
        face((a,b,c,a,c,d),tone,mat)
    def slab(l,r,a,b,tone):
        quad(point(l,a),point(r,a),point(r,b),point(l,b),tone,.249)
    def clear(u,d,r):
        x,z=e.point(u,d)
        if blocked(x,z,r):return False
        return all(math.hypot(x-p[0],z-p[1])>r+.5 for p in (e.bed,e.bins,e.post) if p)
    def reserve(u,start,end,r):
        for i in range(math.ceil(end-start)+1):
            reserved.append((*e.point(u,min(end,start+i)),r))

    # Keep the landing and the last riser exposed. Follow the grade to
    # the near road edge, or finish with a short garden walk on unmapped lots.
    start=1.+max(0,math.ceil(e.drop/.18)-1)*.26
    edge=verge(e,0.,lanes)
    end=5. if edge is None else min(20.,edge-.12)
    style=(seed//17)%3 if e.floors==1 else 0
    if coarse and porch_on(e):
        # Top and front of the sconce remain visible from oblique angles.
        def lamp(u,d,y):
            x,z=e.point(u,d)
            return x,e.main-e.landing+y,z
        a,b=lamp(.78,-.37,1.97),lamp(1.14,-.37,1.97)
        quad(a,b,lamp(1.14,0,1.97),lamp(.78,0,1.97),(.73,.67,.55),.293)
        quad(a,b,lamp(1.14,-.37,1.63),lamp(.78,-.37,1.63),(.73,.67,.55),.293)
    walk=[]
    if end>start+.45:
        count=math.ceil((end-start)/(3. if coarse else (.98,.48,.63)[style]))
        step=(end-start)/count
        for i in range(count):
            a=-start-i*step
            b=a-step
            if (any(not clear(u,b,.09) for u in (-.57,0,.57)) or
                    abs(ground(*e.point(0,b))-ground(*e.point(0,a)))>step*.29):break
            if coarse:
                tone=((.59,.57,.53),(.51,.40,.31),(.44,.45,.41))[style]
                if i==0 and porch_on(e):
                    for u,d in ((-.65,a),(.65,a),(.65,b),(-.65,a),(.65,b),(-.65,b)):
                        face((point(u,d),),((u+.65)/1.3,(d-a)/(b-a),style/2),.332)
                else:slab(-.65,.65,a,b,tone)
            elif style==0:
                slab(-.65,.65,a,b+.018,(.59,.57,.53))
            elif style==1:
                cuts=(-.62,-.31,.31,.62) if i%2 else (-.62,0.,.62)
                for j,(l,r) in enumerate(zip(cuts,cuts[1:])):
                    slab(l+.009,r-.009,a,b+.018,((.47,.35,.29),(.57,.43,.34),(.50,.39,.34))[(i+j)%3])
            else:
                # Irregular, clipped flagstones with grass between them.
                mid=(a+b)/2
                u=.09*(-1 if i%2 else 1)
                ring=[point(u+x,mid+y*step) for x,y in ((-.44,.20),(-.23,.43),(.24,.40),(.46,.18),
                                                        (.39,-.31),(-.18,-.43),(-.48,-.24))]
                for j in range(1,len(ring)-1):
                    face((ring[0],ring[j],ring[j+1]),(.47,.46,.43),.249)
            walk.append((*e.point(0,(a+b)/2),.73))
        reserved.extend(walk)

    # Check the full pad before adding any shelter or vehicle. Never place
    # a speculative driveway on an apartment forecourt or across a road.
    if e.floors==1 and edge and 3.8<edge<21 and seed%9:
        # Prefer the side opposite bin storage in both mesh resolutions.
        sign=1 if seed%3 else -1
        for side in (sign,-sign):
            span=e.sides[side>0] if e.sides else e.width
            u=side*(span+2.35)
            edges=[verge(e,u+du,lanes) for du in (-1.66,0.,1.66)]
            if not all(r and 3.8<r<21 for r in edges) or max(edges)-min(edges)>2:continue
            reach=min(edges)
            profile=[ground(*e.point(u,d)) for d in range(-math.ceil(reach),6)]
            if any(abs(a-b)>.2 for a,b in zip(profile,profile[1:])):continue
            center=e.point(u,1.)
            if any(abs(center[0]-pos[0])<7 and math.dist(center,pos[:2])<7 for pos in parking.values()):continue
            if any(not clear(u+du,i,.62) for i in range(-int(reach-1),6)
                   for du in (0.,-1.21,1.21)):continue
            heights=[ground(*e.point(u+du,d)) for du in (-1.8,0.,1.8) for d in (-.7,2.,5.6)]
            if max(heights)-min(heights)>.29:continue
            closed=seed%4==1 and reach>6.9
            sheltered=closed or seed%4==2
            if sheltered:shelter(e,u,max(heights),face,closed,coarse)
            count=math.ceil((reach+5.6)/(3 if coarse else 1))
            step=(reach+5.48)/count
            tone=(.39,.38,.36) if seed%3 else (.23,.24,.24)
            for i in range(count-1):
                d=5.6-step*i
                slab(u-1.66,u+1.66,d,d-step,tone)
            d=5.6-step*(count-1)
            quad(point(u-1.66,d),point(u+1.66,d),point(u+1.66,.12-edges[2]),
                 point(u-1.66,.12-edges[0]),tone,.249)
            reserve(u,-reach+.2,5.6,1.82)
            if seed%7:
                x,z=e.point(u,-3.76 if closed else 2.32)
                parking['surface',round(x*10),round(z*10)]=(x,z,math.atan2(e.nx,e.nz),'drive')
            break

    # A private bike is a parked vehicle, never a public hire point.
    if not coarse and seed%4==3:
        u=-3.18
        if all(clear(u+a,-1.32,.46) for a in (-.75,0.,.75)):
            x,z=e.point(u,-1.32)
            parking['surface',round(x*10),round(z*10)]=(x,z,math.atan2(-e.nz,e.nx),'bike')
            reserve(u,-1.32,-1.32,1.05)
    if len(walk)>=2:return walk[0][:2],walk[-1][:2]
    return ()


def shelter(e,u,base,face,closed,coarse):
    """Timber carport or single-bay garage, with a pitched roof and fascia."""
    def p(x,h,d):
        a,b=e.point(u+x,d)
        return a,base+h,b
    def quad(a,b,c,d,color):
        face((a,b,c,a,c,d),color,0.)
    def box(x,d,w,r,y,t,color):
        lo=[p(x+i*w,y,d+j*r) for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))]
        hi=[(a,base+t,b) for a,_,b in lo]
        for i in range(4):quad(lo[i-1],lo[i],hi[i],hi[i-1],color)
        quad(*hi,color)
    timber=(.43,.32,.22)
    trim=(.78,.75,.65)
    roof=(.24,.26,.27)
    for side in (-1,1):
        if coarse:
            quad(p(1.8*side,2.56,-.88),p(1.8*side,2.56,5.72),p(0,3.26,5.72),p(0,3.26,-.88),roof)
            for a,b in (((-.6,5.42),) if closed else ((-.6,-.44),(5.26,5.42))):
                x=side*1.56
                quad(p(x,0,a),p(x,0,b),p(x,2.56,b),p(x,2.56,a),timber)
            if closed:
                d=side*3.01+2.41
                quad(p(-1.56,0,d),p(1.56,0,d),p(1.56,2.56,d),p(-1.56,2.56,d),trim)
            continue
        for d in (-.58,2.42,5.42):box(1.56*side,d,.085,.085,-.36,2.49,timber)
        box(1.56*side,2.42,.10,3.15,2.39,2.61,timber)
        if closed:box(1.58*side,2.42,.06,3.,-.34,2.48,(.47,.53,.53))
        quad(p(1.8*side,2.56,-.88),p(1.8*side,2.56,5.72),p(0,3.26,5.72),p(0,3.26,-.88),roof)
        box(1.78*side,2.42,.035,3.31,2.44,2.57,trim)
    if coarse:return
    for d in (-.88,5.72):
        face((p(-1.8,2.56,d),p(1.8,2.56,d),p(0,3.26,d)),trim,0.)
        box(0,d,1.8,.04,2.38,2.56,trim)
    if closed:
        box(0,5.42,1.58,.08,-.38,2.48,(.47,.53,.53))
        box(0,-.60,1.50,.07,-.36,2.44,roof)
        for i in range(5):
            y=.47*i
            box(0,-.68,1.46,.025,y,y+.45,trim)
            for j in (-1,0,1):
                box(j*.95,-.71,.41,.016,y+.06,y+.39,(.18,.26,.31) if i==4 else (.65,.62,.53))
