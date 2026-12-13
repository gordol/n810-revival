"""Join visible terrain surfaces where a higher-detail square cuts a coarser mesh."""
import math

from pnw.elevation import surface
from pnw.scenic_highways import STEP


def cuts(start,end,fixed,origin,across,step,stride):
    """The edge bends at both grid lines and triangle diagonals (u + v = 1)."""
    diagonal=1.-((fixed-across)/stride)%1.
    for i in range(math.floor((start-origin)/step),math.ceil((end-origin)/step)):
        for at in (origin+i*step,origin+(i+diagonal)*step):
            if start<at<end:yield at


def fallback_height(ground,x,z):
    # scenic_highways.mesh samples the active terrain only at 256 m vertices.
    # Between them match the actual rendered triangles, including their inset.
    a,b=math.floor(x/STEP)*STEP,math.floor(z/STEP)*STEP
    u,v=(x-a)/STEP,(z-b)/STEP
    if u+v>1:
        a,b=a+STEP,b+STEP
        u,v=1-u,1-v
        step=-STEP
    else:step=STEP
    return ground(a,b)*(1-u-v)+ground(a+step,b)*u+ground(a,b+step)*v-.04


def join(ground,x,z,face,radius=2200):
    """Run on the scenery worker with the same immutable snapshot as the roads."""
    if not getattr(ground,'regions',()):return
    base=ground.base
    regions=[(cx,cz,r,grid) for _,cx,cz,r,grid in ground.regions
             if abs(cx-x)<=r+radius and abs(cz-z)<=r+radius]
    for vertical in (False,True):
        def point(t,h):return (h,t) if vertical else (t,h)
        u,v=point(x,z)
        boxes=[(*point(cx,cz),r) for cx,cz,r,_ in regions]
        edges=set()
        for a,b,r in boxes:
            for h in (b-r,b+r):
                if abs(h-v)>radius:continue
                start,end=max(u-radius,a-r),min(u+radius,a+r)
                # Split at changes of neighbor, including overlapping photo
                # tiles that mask just one part of this edge.
                limits={start,end}
                for c,d,w in boxes:
                    if abs(h-d)<=w:
                        limits.update(t for t in (c-w,c+w) if start<t<end)
                limits=sorted(limits)
                for lo,hi in zip(limits,limits[1:]):
                    if (lo,hi,h) in edges:continue
                    edges.add((lo,hi,h))
                    middle=(lo+hi)*.5
                    sides=[ground.grid_at(*point(middle,h+offset)) for offset in (-.01,.01)]
                    if sides[0] is sides[1]:continue
                    samples={lo,hi}
                    heights=[]
                    for grid in sides:
                        ox,oz=point(grid.origin.x,grid.origin.z)
                        dx,dz=point(grid.dx,grid.dz)
                        nx,nz=point(grid.nx,grid.nz)
                        if grid is base and not (ox<=middle<=ox+dx*(nx-1) and oz<=h<=oz+dz*(nz-1)):
                            samples.update(cuts(lo,hi,h,0,0,STEP,STEP))
                            heights.append(lambda px,pz:fallback_height(ground,px,pz))
                        else:
                            samples.update(cuts(lo,hi,h,ox,oz,dx,dz))
                            heights.append(lambda px,pz,g=grid:surface(g,px,pz))
                    previous=None
                    for t in sorted(samples):
                        px,pz=point(t,h)
                        low,high=sorted(f(px,pz) for f in heights)
                        pair=((px,low,pz),(px,high,pz))
                        if previous:
                            a0,a1=previous
                            if max(high-low,a1[1]-a0[1])>.01:
                                # Plain earth, outside the photo discard range.
                                # Never change the collision or elevation grid.
                                face((a0,a1,pair[0],pair[0],a1,pair[1]),(.24,.35,.20),.196)
                        previous=pair
