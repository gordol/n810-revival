"""Piecewise planar roofs clipped to the mapped building footprint."""
from functools import lru_cache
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
        self.wings=False
        if shape=='hipped' and 6<=len(points)<=64 and rise and not tags.get('roof_direction'):
            turns=[_cross(points[i-2],points[i-1],points[i]) for i in range(len(points))]
            self.wings=min(turns)<-.1 and max(turns)>.1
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


def _cross(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


@lru_cache(maxsize=512)
def wing_roof(points,triangles):
    """Approximate a hip over each wing of a concave survey outline.

    Replace long ear diagonals by local ones inside convex pairs. Their
    shared midpoints give a continuous ridge graph with level perimeter
    eaves. Normalize the deepest point to the imported roof height.
    """
    if len(triangles)!=len(points)-2:return ()
    edges=list(zip(points,points[1:]+points[:1]))
    spans={}
    def attach(tri):
        a,b,c=tri
        for u,v,w in ((a,b,c),(b,c,a),(c,a,b)):spans[u,v]=w
    for tri in triangles:attach(tri)
    for _ in range(8):
        changed=False
        for a,b in list(spans):
            if a>b:continue
            c,d=spans.get((a,b)),spans.get((b,a))
            if not c or not d or math.dist(c,d)>=math.dist(a,b)-.01:continue
            if min(_cross(c,d,b),_cross(d,c,a))<=.0001:continue
            del spans[a,b],spans[b,a]
            attach((c,d,b))
            attach((d,c,a))
            changed=True
        if not changed:break

    def setback(p):
        x,z=p
        best=math.inf
        for (u,v),(a,b) in edges:
            dx,dz=a-u,b-v
            t=max(0.,min(1.,((x-u)*dx+(z-v)*dz)/max(.0001,dx*dx+dz*dz)))
            best=min(best,math.hypot(x-u-t*dx,z-v-t*dz))
        return best
    heights=dict.fromkeys(points,0.)
    panels=[]
    for (a,b),c in spans.items():
        if a!=min(a,b,c):continue
        mids=[]
        for u,v in ((a,b),(b,c),(c,a)):
            p=((u[0]+v[0])*.5,(u[1]+v[1])*.5)
            if p not in heights:heights[p]=setback(p) if (v,u) in spans else 0.
            mids.append(p)
        # At a convex corner, run a hip from the tip to the ridge
        # instead of leaving a horizontal patch between perimeter edges.
        corners=(a,b,c)
        live=[i for i,p in enumerate(mids) if heights[p]>0]
        if len(live)==1:
            i=live[0]
            p=mids[i]
            panels.extend(((corners[i],p,corners[i-1]),(p,corners[(i+1)%3],corners[i-1])))
        else:
            l,m,n=mids
            panels.extend(((a,l,n),(l,b,m),(n,m,c),(l,m,n)))
    rise=max(heights.values())
    if rise<.5:return ()
    return tuple(tuple((x,heights[x,z]/rise,z) for x,z in tri) for tri in panels)


def roof_cap(form,points,triangles,face,wall,roof,material,*,trim=False):
    """Close the gap from the level wall heads to the sloping roof."""
    if form.wings:
        triangles=tuple(triangles)
        panels=wing_roof(tuple(points),triangles)
        if panels:
            for tri in panels:
                face(tuple((x,form.eave+h*form.rise,z) for x,h,z in tri),roof,material)
            return
    if trim:
        winding=1 if sum(a*d-b*c for (a,b),(c,d) in zip(points,points[1:]+points[:1]))>=0 else -1
    for a,b in zip(points,points[1:]+points[:1]):
        edge=form.edge(a,b)
        for p,q in zip(edge,edge[1:]):
            low=(p[0],form.eave,p[1]);end=(q[0],form.eave,q[1])
            high=(p[0],form.top(p),p[1]);far=(q[0],form.top(q),q[1])
            if high[1]>form.eave+.001 or far[1]>form.eave+.001:
                face((low,end,far,low,far,high),wall,0.)
            if trim:
                # Fold the fascia over the contour of the cut plane. Use
                # the same breaks as the roof so the rake meets the ridge.
                length=math.dist(p,q)
                if length<.12:continue
                nx,nz=winding*(q[1]-p[1])/length,winding*(p[0]-q[0])/length
                u=(p[0]+nx*.11,high[1],p[1]+nz*.11)
                v=(q[0]+nx*.11,far[1],q[1]+nz*.11)
                l=(u[0],u[1]-.15,u[2]);r=(v[0],v[1]-.15,v[2])
                face((high,far,v,high,v,u),roof,material)
                face((l,r,v,l,v,u),tuple(.08+.46*c for c in roof),0.)
    form.surface(triangles,face,roof,material)
