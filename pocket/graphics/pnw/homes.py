"""Seeded residential exteriors on surveyed footprints."""
import math
from pnw.building_exteriors import mapped_color


# Dedicated material identifies a load-bearing pitched roof to the collision index.
ROOF_MATERIAL=.001
SNOW_ROOF_MATERIAL=.292

# Cedar, sage, slate blue, cream, deep green, and painted timber finishes.
SIDING=((.60,.40,.26),(.50,.58,.47),(.38,.48,.56),(.84,.80,.67),
        (.24,.37,.32),(.72,.73,.67),(.56,.32,.29),(.28,.34,.40),
        (.70,.61,.46),(.48,.52,.52),(.75,.77,.72),(.66,.68,.54))
ROOF=((.25,.27,.27),(.34,.29,.25),(.22,.27,.30),(.36,.35,.32))


def house(points,triangles,ground,face,height,seed,tags,detail):
    edges=list(zip(points,points[1:]+points[:1]))
    a,b=max(edges,key=lambda e:math.dist(*e))
    length=math.dist(a,b)
    if length<1:return
    dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
    def across(p):return (p[0]-a[0])*dz-(p[1]-a[1])*dx
    values=list(map(across,points))
    half=(max(values)-min(values))/2
    if half<.15:return
    mid=min(values)+half
    base=ground(sum(x for x,z in points)/len(points),sum(z for x,z in points)/len(points))
    shape=tags.get('roof','')
    year=str(tags.get('year',''))[:4]
    year=int(year) if year.isdigit() else 0
    # Stable styles for unmapped finishes: Craftsman, postwar ranch and
    # contemporary timber. Surveyed roof shapes take precedence.
    style=(0 if tags.get('home')=='bungalow' or 1890<=year<1945 else
           1 if 1945<=year<=1975 else 2 if year>=1990 else seed%3)
    if not shape and style==2 and seed%5==0:shape='skillion'
    rise=0 if shape=='flat' else min(half*(.56,.29,.43)[style],height*.4)
    eave=base+height-rise
    entry_ground=ground((a[0]+b[0])*.5,(a[1]+b[1])*.5)
    floor=min(entry_ground+(.65,.40,.55)[style],max(base,eave-2.7))
    def along(p):return (p[0]-a[0])*dx+(p[1]-a[1])*dz
    ends=list(map(along,points))
    start,end=min(ends),max(ends)
    planes=[lambda p:(across(p)-mid)/half+1,lambda p:1-(across(p)-mid)/half]
    if not rise:planes=[lambda p:0.]
    elif shape in ('skillion','shed'):planes=[lambda p:(across(p)-mid+half)/(2*half)]
    elif shape in ('hipped','pyramidal'):
        run=(end-start)/2 if shape=='pyramidal' else min(half,(end-start)/2)
        planes.extend((lambda p:(along(p)-start)/run,lambda p:(end-along(p))/run))
    def top(p):return eave+rise*min(plane(p) for plane in planes)
    siding=mapped_color(tags.get('wall_color')) or SIDING[(seed//7)%len(SIDING)]
    roof=mapped_color(tags.get('roof_color')) or ROOF[(seed//47)%len(ROOF)]
    trim=(.85,.83,.74) if style!=2 else (.34,.33,.29)
    for p,q in edges:
        lo=(p[0],min(floor,ground(*p)-1),p[1]);ro=(q[0],min(floor,ground(*q)-1),q[1])
        lt=(p[0],floor,p[1]);rt=(q[0],floor,q[1])
        face((lo,ro,rt,lo,rt,lt),(.50,.49,.45),0.)
    for l,r in edges:
        material=.284
        if style==2:material=.285 if abs(r[0]-l[0])>=abs(r[1]-l[1]) else .286
        breaks={0.,1.}
        for i,plane in enumerate(planes):
            for other in planes[i+1:]:
                u,v=plane(l)-other(l),plane(r)-other(r)
                if u*v<0:
                    t=u/(u-v)
                    p=(l[0]+t*(r[0]-l[0]),l[1]+t*(r[1]-l[1]))
                    if plane(p)<=min(f(p) for f in planes)+1e-8:breaks.add(t)
        chain=[(l[0]+t*(r[0]-l[0]),l[1]+t*(r[1]-l[1])) for t in sorted(breaks)]
        for p,q in zip(chain,chain[1:]):
            lo=(p[0],floor,p[1]);ro=(q[0],floor,q[1])
            lt=(p[0],top(p),p[1]);rt=(q[0],top(q),q[1])
            face((lo,ro,rt,lo,rt,lt),siding,material)
    for tri in triangles:
        for plane in planes:
            polygon=list(tri)
            for other in planes:
                if other is plane:continue
                clipped=[]
                for p,q in zip(polygon,polygon[1:]+polygon[:1]):
                    u,v=other(p)-plane(p),other(q)-plane(q)
                    if u>=0:clipped.append(p)
                    if u*v<0:
                        t=u/(u-v)
                        clipped.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
                polygon=clipped
            vertices=[(p[0],top(p),p[1]) for p in polygon]
            for i in range(1,len(vertices)-1):face((vertices[0],vertices[i],vertices[i+1]),roof,ROOF_MATERIAL)
    if not detail:return
    winding=1 if sum(p[0]*q[1]-p[1]*q[0] for p,q in edges)>0 else -1
    for p,q in edges:
        span=math.dist(p,q)
        if span<3.:continue
        ux,uz=(q[0]-p[0])/span,(q[1]-p[1])/span
        def panel(left,right,bottom,upper,depth,color):
            vertices=[]
            for t,h in ((left,bottom),(right,bottom),(right,upper),(left,upper)):
                x,z=p[0]+t*ux,p[1]+t*uz
                vertices.append((x+winding*uz*depth,floor+h,z-winding*ux*depth))
            l,r,s,t=vertices
            face((l,r,s,l,s,t),color,0.)
        # Trim follows the wall under each eave, even on sloping streets.
        if abs(across(p)-across(q))<.12:
            band=[]
            for t,h in ((0.,-.16),(span,-.16),(span,0.),(0.,0.)):
                x,z=p[0]+t*ux,p[1]+t*uz
                band.append((x+winding*uz*.09,top((x,z))+h,z-winding*ux*.09))
            l,r,s,t=band
            face((l,r,s,l,s,t),trim,0.)
        bays=max(1,min(8,int(span/3)))
        for i in range(bays):
            center=span*(i+.5)/bays
            x,z=p[0]+center*ux,p[1]+center*uz
            # Leave basement glazing or a crawl-space vent exposed only
            # where the terrain clears both ends of the opening.
            exposure=floor-max(ground(x+t*ux,z+t*uz) for t in (-.65,.65))
            if exposure>1.3:
                panel(center-.62,center+.62,-.93,-.30,.04,trim)
                panel(center-.53,center+.53,-.85,-.38,.07,(.24,.31,.33))
            elif exposure>.46 and i%2==0:
                panel(center-.26,center+.26,-.33,-.17,.04,(.25,.27,.25))
            if top((x,z))-floor>5.25:
                panel(center-.72,center+.72,3.35,4.62,.05,trim)
                panel(center-.62,center+.62,3.46,4.51,.08,(.26,.37,.41))
            if p==a and i==bays//2:
                panel(center-.61,center+.61,0,2.2,.045,trim)
                panel(center-.5,center+.5,0,2.1,.08,(.30,.20,.15))
                # A small covered stoop gives timber houses a sheltered entrance.
                # Keep the porch and posts within the width of their host wall.
                outer=.95 if span<6 else 1.35
                outer=min(outer*(1.30 if style==0 else 1.),center-.2,span-center-.2)
                for side in (-outer,outer):
                    panel(center+side-.06,center+side+.06,0,2.3,.9,(.76,.73,.64))
                def canopy(t,depth,h):
                    x,z=p[0]+t*ux,p[1]+t*uz
                    return x+winding*uz*depth,floor+h,z-winding*ux*depth
                drop=max(0.,floor-ground(x+winding*uz,z-winding*ux))
                steps=min(9,math.ceil(drop/.18))
                for step in range(steps):
                    near=0. if step==0 else 1.+(step-1)*.26
                    far=1.+step*.26
                    y=-step*drop/steps
                    for coords in (((-outer,near,y),(outer,near,y),(outer,far,y),(-outer,far,y)),
                                   ((-outer,far,y),(outer,far,y),(outer,far,y-drop/steps),(-outer,far,y-drop/steps))):
                        l,r,s,t=[canopy(u+center,d,h) for u,d,h in coords]
                        face((l,r,s,l,s,t),(.53,.51,.46),0.)
                for side in (-outer-.14,outer+.14):
                    l=canopy(center+side,.02,2.32);r=canopy(center+side,1.08,2.32)
                    m=canopy(center,.02,2.90);n=canopy(center,1.08,2.90)
                    face((l,r,n,l,n,m),roof,ROOF_MATERIAL)
                face((canopy(center-outer-.14,1.08,2.32),canopy(center+outer+.14,1.08,2.32),
                      canopy(center,1.08,2.90)),siding,0.)
            else:
                panel(center-.77,center+.77,.85,2.05,.05,trim)
                panel(center-.68,center+.68,.94,1.96,.08,(.26,.37,.41))
                panel(center-.035,center+.035,.94,1.96,.10,(.76,.74,.68))
