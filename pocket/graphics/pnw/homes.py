"""Seeded residential exteriors on surveyed footprints."""
import math
from pnw.building_exteriors import mapped_color


# Dedicated material identifies a load-bearing pitched roof to the collision index.
ROOF_MATERIAL=.001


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
    rise=0 if shape=='flat' else min(half*(.32+(seed%5)*.055),height*.4)
    year=str(tags.get('year',''))[:4]
    if not shape and year.isdigit() and 1945<=int(year)<=1975:rise=min(rise,half*.3)
    eave=base+height-rise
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
    siding=((.44,.53,.49),(.63,.58,.48),(.43,.49,.54),(.69,.66,.56))[seed%4]
    roof=((.26,.28,.27),(.32,.27,.23),(.24,.28,.30))[seed%3]
    siding=mapped_color(tags.get('wall_color')) or siding
    roof=mapped_color(tags.get('roof_color')) or roof
    for l,r in edges:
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
            lo=(p[0],ground(*p)-1,p[1]);ro=(q[0],ground(*q)-1,q[1])
            lt=(p[0],top(p),p[1]);rt=(q[0],top(q),q[1])
            face((lo,ro,rt,lo,rt,lt),siding,.284)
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
                vertices.append((x+winding*uz*depth,ground(x,z)+h,z-winding*ux*depth))
            l,r,s,t=vertices
            face((l,r,s,l,s,t),color,0.)
        # Trim follows the wall under each eave, even on sloping streets.
        if abs(across(p)-across(q))<.12:
            band=[]
            for t,h in ((0.,-.16),(span,-.16),(span,0.),(0.,0.)):
                x,z=p[0]+t*ux,p[1]+t*uz
                band.append((x+winding*uz*.09,top((x,z))+h,z-winding*ux*.09))
            l,r,s,t=band
            face((l,r,s,l,s,t),(.84,.81,.72),0.)
        bays=max(1,min(8,int(span/3)))
        for i in range(bays):
            center=span*(i+.5)/bays
            x,z=p[0]+center*ux,p[1]+center*uz
            if top((x,z))-ground(x,z)>5.25:
                panel(center-.72,center+.72,3.35,4.62,.05,(.84,.81,.72))
                panel(center-.62,center+.62,3.46,4.51,.08,(.26,.37,.41))
            if p==a and i==bays//2:
                panel(center-.61,center+.61,0,2.2,.045,(.84,.81,.72))
                panel(center-.5,center+.5,0,2.1,.08,(.30,.20,.15))
                # A small covered stoop gives timber houses a sheltered entrance.
                # Keep the porch and posts within the width of their host wall.
                outer=.95 if span<6 else 1.35
                for side in (-outer,outer):
                    panel(center+side-.06,center+side+.06,0,2.3,.9,(.76,.73,.64))
                def canopy(t,depth,h):
                    x,z=p[0]+t*ux,p[1]+t*uz
                    return x+winding*uz*depth,ground(x,z)+h,z-winding*ux*depth
                for side in (-outer-.14,outer+.14):
                    l=canopy(center+side,.02,2.32);r=canopy(center+side,1.08,2.32)
                    m=canopy(center,.02,2.90);n=canopy(center,1.08,2.90)
                    face((l,r,n,l,n,m),roof,ROOF_MATERIAL)
                face((canopy(center-outer-.14,1.08,2.32),canopy(center+outer+.14,1.08,2.32),
                      canopy(center,1.08,2.90)),siding,0.)
            else:
                panel(center-.77,center+.77,.85,2.05,.05,(.84,.81,.72))
                panel(center-.68,center+.68,.94,1.96,.08,(.26,.37,.41))
                panel(center-.035,center+.035,.94,1.96,.10,(.76,.74,.68))
