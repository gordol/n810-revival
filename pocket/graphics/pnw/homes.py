"""Seeded residential exteriors on surveyed footprints."""
import math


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
    def top(p):return eave+rise*(1-abs(across(p)-mid)/half)
    siding=((.44,.53,.49),(.63,.58,.48),(.43,.49,.54),(.69,.66,.56))[seed%4]
    roof=((.26,.28,.27),(.32,.27,.23),(.24,.28,.30))[seed%3]
    for l,r in edges:
        chain=[l]
        u,v=across(l)-mid,across(r)-mid
        if u*v<0:
            t=u/(u-v)
            chain.append((l[0]+t*(r[0]-l[0]),l[1]+t*(r[1]-l[1])))
        chain.append(r)
        for p,q in zip(chain,chain[1:]):
            lo=(p[0],ground(*p)-1,p[1]);ro=(q[0],ground(*q)-1,q[1])
            lt=(p[0],top(p),p[1]);rt=(q[0],top(q),q[1])
            face((lo,ro,rt,lo,rt,lt),siding,0.)
    for tri in triangles:
        for sign in (-1,1):
            polygon=[]
            for p,q in zip(tri,tri[1:]+tri[:1]):
                u,v=sign*(across(p)-mid),sign*(across(q)-mid)
                if u>=0:polygon.append(p)
                if u*v<0:
                    t=u/(u-v)
                    polygon.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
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
        bays=max(1,min(8,int(span/3)))
        for i in range(bays):
            center=span*(i+.5)/bays
            if p==a and i==bays//2:
                panel(center-.5,center+.5,0,2.1,.08,(.30,.20,.15))
                panel(center-.76,center+.76,2.12,2.25,.35,siding)
            else:
                panel(center-.77,center+.77,.85,2.05,.05,(.84,.81,.72))
                panel(center-.68,center+.68,.94,1.96,.08,(.26,.37,.41))
                panel(center-.035,center+.035,.94,1.96,.10,(.76,.74,.68))
