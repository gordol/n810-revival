"""Piecewise planar roofs clipped to the mapped building footprint."""
import math


class RoofForm:
    def __init__(self,points,shape,peak,height,pitch,minimum_eave=0.):
        edges=list(zip(points,points[1:]+points[:1]))
        a,b=max(edges,key=lambda e:math.dist(*e))
        length=max(.001,math.dist(a,b))
        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
        def across(p):return (p[0]-a[0])*dz-(p[1]-a[1])*dx
        values=list(map(across,points))
        half=max(.001,(max(values)-min(values))/2)
        mid=min(values)+half
        rise=0 if shape=='flat' else min(half*pitch,height*.4,max(0.,height-minimum_eave))
        def along(p):return (p[0]-a[0])*dx+(p[1]-a[1])*dz
        ends=list(map(along,points))
        start,end=min(ends),max(ends)
        planes=[lambda p:(across(p)-mid)/half+1,lambda p:1-(across(p)-mid)/half]
        if not rise:planes=[lambda p:0.]
        elif shape=='gambrel':
            # Outer slopes twice as steep, meeting the upper ones halfway up the run.
            planes=[lambda p:(across(p)-mid)/half*1.5+1.5,lambda p:1.5-(across(p)-mid)/half*1.5,
                    lambda p:(across(p)-mid)/half*.5+1,lambda p:1-(across(p)-mid)/half*.5]
        elif shape in ('skillion','shed'):planes=[lambda p:(across(p)-mid+half)/(2*half)]
        elif shape in ('hipped','pyramidal'):
            run=(end-start)/2 if shape=='pyramidal' else min(half,(end-start)/2)
            planes.extend((lambda p:(along(p)-start)/run,lambda p:(end-along(p))/run))
        self.planes=planes
        self.rise=rise
        self.eave=peak-rise

    def top(self,p):
        return self.eave+self.rise*min(plane(p) for plane in self.planes)

    def edge(self,l,r):
        breaks={0.,1.}
        for i,plane in enumerate(self.planes):
            for other in self.planes[i+1:]:
                u,v=plane(l)-other(l),plane(r)-other(r)
                if u*v<0:
                    t=u/(u-v)
                    p=(l[0]+t*(r[0]-l[0]),l[1]+t*(r[1]-l[1]))
                    if plane(p)<=min(f(p) for f in self.planes)+1e-8:breaks.add(t)
        return [(l[0]+t*(r[0]-l[0]),l[1]+t*(r[1]-l[1])) for t in sorted(breaks)]

    def surface(self,triangles,face,color,material):
        for tri in triangles:
            for plane in self.planes:
                polygon=list(tri)
                for other in self.planes:
                    if other is plane:continue
                    clipped=[]
                    for p,q in zip(polygon,polygon[1:]+polygon[:1]):
                        u,v=other(p)-plane(p),other(q)-plane(q)
                        if u>=0:clipped.append(p)
                        if u*v<0:
                            t=u/(u-v)
                            clipped.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
                    polygon=clipped
                vertices=[(p[0],self.top(p),p[1]) for p in polygon]
                for i in range(1,len(vertices)-1):face((vertices[0],vertices[i],vertices[i+1]),color,material)


def mapped_roof(points,tags,peak,height,solid):
    shape=tags.get('roof')
    if solid and shape in ('gabled','gambrel','hipped','pyramidal','shed','skillion'):
        return RoofForm(points,shape,peak,height,.45,minimum_eave=min(3.45,height*.85))


def roof_cap(form,points,triangles,face,wall,roof,material):
    """Close the gap from the level wall heads to the sloping roof."""
    for a,b in zip(points,points[1:]+points[:1]):
        edge=form.edge(a,b)
        for p,q in zip(edge,edge[1:]):
            low=(p[0],form.eave,p[1]);end=(q[0],form.eave,q[1])
            high=(p[0],form.top(p),p[1]);far=(q[0],form.top(q),q[1])
            if high[1]>form.eave+.001 or far[1]>form.eave+.001:
                face((low,end,far,low,far,high),wall,0.)
    form.surface(triangles,face,roof,material)
