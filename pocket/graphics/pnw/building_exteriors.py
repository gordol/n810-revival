"""Exterior finishes for mapped buildings. Coordinates are world metres."""
from functools import lru_cache
import math


@lru_cache(maxsize=256)
def mapped_color(value):
    if not isinstance(value,str) or not value:return None
    from PIL import ImageColor
    try:
        rgb=ImageColor.getrgb(value.strip().replace('_','').replace(' ',''))
    except ValueError:return None
    return tuple(c/255 for c in rgb[:3])


def warehouse(ring,triangles,ground,face,height,seed,tags,detail):
    cx=sum(x for x,z in ring)/len(ring)
    cz=sum(z for x,z in ring)/len(ring)
    top=ground(cx,cz)+height
    color=mapped_color(tags.get('wall_color')) or ((.64,.65,.61),(.62,.52,.43),(.42,.52,.55))[seed%3]
    roof=mapped_color(tags.get('roof_color')) or (.55,.57,.56)
    edges=list(zip(ring,ring[1:]+ring[:1]))
    dock=max(edges,key=lambda edge:math.dist(*edge))
    winding=1 if sum(x*v-z*u for (x,z),(u,v) in edges)>0 else -1
    for a,b in edges:
        ax,az=a;bx,bz=b
        ay=ground(ax,az);by=ground(bx,bz)
        lo=(ax,ay-1,az);end=(bx,by-1,bz);hi=(ax,top,az);far=(bx,top,bz)
        face((lo,end,far,lo,far,hi),color,.283)
        span=math.dist(a,b)
        if not detail or (a,b)!=dock or span<10 or height<4:continue
        ux,uz=(bx-ax)/span,(bz-az)/span
        def panel(l,r,h1,h2,depth,tone):
            points=[]
            for t,h in ((l,h1),(r,h1),(r,h2),(l,h2)):
                x,z=ax+ux*t,az+uz*t
                points.append((x+winding*uz*depth,min(top-.1,threshold+h),z-winding*ux*depth))
            p,q,s,t=points
            face((p,q,s,p,s,t),tone,0.)
        count=min(6,max(1,int(span/11)))
        for i in range(count):
            center=span*(i+.5)/count
            threshold=ground(ax+ux*center,az+uz*center)
            panel(center-1.9,center+1.9,.15,3.7,.05,(.20,.23,.23))
            panel(center-1.6,center+1.6,.35,3.5,.08,(.47,.50,.49))
            panel(center-1.6,center+1.6,2.5,2.83,.10,(.25,.31,.32))
    for tri in triangles:face([(x,top,z) for x,z in tri],roof,0.)
