"""Piecewise planar roofs clipped to the mapped building footprint."""
import math


PITCHED={'gabled','gambrel','hipped','half-hipped','pyramidal','shed','skillion','round','saltbox'}
COMPASS='N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW'.split()


def axes(points,tags):
    a,b=max(zip(points,points[1:]+points[:1]),key=lambda e:math.dist(*e))
    length=max(.001,math.dist(a,b))
    dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
    # roof:direction points downhill clockwise from north. World +z is north.
    raw=str(tags.get('roof_direction','')).strip().upper()
    try:bearing=COMPASS.index(raw)*22.5 if raw in COMPASS else float(raw) if raw else None
    except ValueError:bearing=None
    if bearing is not None and math.isfinite(bearing):
        angle=math.radians(bearing%360)
        dx,dz=math.cos(angle),-math.sin(angle)
    elif tags.get('roof_orientation')=='across':dx,dz=-dz,dx
    def across(p):return (p[0]-a[0])*dz-(p[1]-a[1])*dx
    def along(p):return (p[0]-a[0])*dx+(p[1]-a[1])*dz
    values=list(map(across,points))
    half=max(.001,(max(values)-min(values))/2)
    return (along,across),min(values),half


class RoofForm:
    def __init__(self,points,shape,peak,height,pitch,minimum_eave=0.,tags=None):
        tags=tags or {}
        (along,across),low,half=axes(points,tags)
        mid=low+half
        rise=0 if shape=='flat' else min(half*pitch,height*.4,max(0.,height-minimum_eave))
        if shape!='flat' and 'roof_height' in tags:
            rise=min(max(0.,tags['roof_height']),height-.1)
        ends=list(map(along,points))
        start,end=min(ends),max(ends)
        planes=[lambda p:(across(p)-mid)/half+1,lambda p:1-(across(p)-mid)/half]
        if not rise:planes=[lambda p:0.]
        elif shape=='gambrel':
            # Outer slopes twice as steep, meeting the upper ones halfway up the run.
            planes=[lambda p:(across(p)-mid)/half*1.5+1.5,lambda p:1.5-(across(p)-mid)/half*1.5,
                    lambda p:(across(p)-mid)/half*.5+1,lambda p:1-(across(p)-mid)/half*.5]
        elif shape in ('skillion','shed'):planes=[lambda p:(across(p)-mid+half)/(2*half)]
        elif shape=='saltbox':
            planes=[lambda p:(across(p)-low)/(.7*half),lambda p:(low+2*half-across(p))/(1.3*half)]
        elif shape=='round':
            # Four chords across a barrel vault, clipped like the other roof planes.
            def chord(i):
                a,b=i*.5,(i+1)*.5
                h=math.sqrt(1-a*a)
                slope=(math.sqrt(1-b*b)-h)*2
                return lambda p:h+slope*((across(p)-mid)/half-a)
            planes=[chord(i) for i in range(-2,2)]
        elif shape in ('hipped','pyramidal','half-hipped'):
            run=(end-start)/2 if shape=='pyramidal' else min(half,(end-start)/2)
            run=max(.001,run)
            lift=.5 if shape=='half-hipped' else 0.
            planes.extend((lambda p:lift+(along(p)-start)/run,lambda p:lift+(end-along(p))/run))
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
    if solid and shape in PITCHED:
        return RoofForm(points,shape,peak,height,.45,minimum_eave=min(3.45,height*.85),tags=tags)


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
