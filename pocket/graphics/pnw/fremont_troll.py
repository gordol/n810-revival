"""Stationary concrete sculpture and the bridge bay above Troll Avenue."""
from functools import lru_cache
import math
from pathlib import Path
import struct
import zlib


BEETLE_SLOT=('fremont-troll','beetle')


@lru_cache(maxsize=1)
def sculpture():
    raw=zlib.decompress((Path(__file__).resolve().parents[1]/'assets/seattle/fremont-troll.mesh.zlib').read_bytes())
    count,=struct.unpack_from('<I',raw)
    end=4+9*count
    return tuple(struct.iter_unpack('<3h3B',raw[4:end])),tuple(struct.iter_unpack('<3H',raw[end:]))


def beetle_pose():
    from pnw.market_visit import site
    cx,cz=site('fremont-troll')
    # The fingers curl over the driver's side, with the nose facing the approach.
    return cx+2.35,cz-1.66,math.pi-.09


def append(mesh,x,z,ground,bridges):
    from pnw.market_visit import site
    cx,cz=site('fremont-troll')
    if max(abs(x-cx),abs(z-cz))>900:return
    base=ground(cx,cz)
    vertices,faces=sculpture()
    # Right and forward in the frontal reference are east and south in the world.
    vertices=[(cx+u*.001,base+h*.001,cz-v*.001,r/255,g/255,b/255,0.)
              for u,h,v,r,g,b in vertices]
    for face in faces:
        for i in face:mesh.extend(vertices[i])

    def quad(a,b,c,d,tone):
        for u,h,v in (a,b,c,a,c,d):
            mesh.extend((cx+u,base+h,cz-v,tone,tone*.976,tone*.92,0.))

    def box(left,right,bottom,top,near,far,tone):
        quad((left,bottom,near),(right,bottom,near),(right,top,near),(left,top,near),tone)
        quad((right,bottom,far),(left,bottom,far),(left,top,far),(right,top,far),tone*.91)
        for side in (left,right):
            quad((side,bottom,far),(side,bottom,near),(side,top,near),(side,top,far),tone*.84)
        for level in (top,bottom):
            quad((left,level,near),(right,level,near),(right,level,far),(left,level,far),tone*.94)

    # Sample the mapped highway to attach each rib to its own underside.
    # The east sidewalk has its own deck and grade.
    def soffit(v):
        if bridges:
            wx,wz=cx-2,cz-v
            for _,kind,w,a,b,length,h,grade in bridges.cells.get((math.floor(wx/32),math.floor(wz/32)),()):
                if kind not in ('trunk','motorway'):continue
                dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
                along=(wx-a[0])*dx+(wz-a[1])*dz
                if 0<=along<=length and abs((wx-a[0])*dz-(wz-a[1])*dx)<w:
                    return h+along*grade-base-.12
        return None

    for v in (-5.,1.,7.):
        top=soffit(v)
        if top is None or top<6:continue
        left,right=-7.8,4.8
        for side,sign in ((left,1),(right,-1)):
            bottom=ground(cx+side,cz-v)-base-.3
            box(side-.49,side+.49,bottom,top-.8,v+.49,v-.49,.58)
            box(side-.63,side+.63,bottom,bottom+.85,v+.57,v-.57,.53)
            box(side-.62,side+.62,top-2.45,top-2.13,v+.6,v-.6,.63)
            last=(side,top-2.18)
            for k in range(1,7):
                a=k*math.pi/12
                u=side+sign*(1-math.cos(a))*1.75
                h=top-2.18+1.36*math.sin(a)
                for d in (v-.42,v+.42):
                    quad((*last,d),(u,h,d),(u,top,d),(last[0],top,d),.57)
                quad((*last,v-.42),(*last,v+.42),(u,h,v+.42),(u,h,v-.42),.44)
                last=u,h
        box(left+1.72,right-1.72,top-.84,top,v+.42,v-.42,.57)

    # Earth at the back rises into the figure. The stair climbs beside its right hand.
    for left,right in ((-6.,-3.7),(-3.7,-1.5),(-1.5,1.),(1.,3.6)):
        quad((left,-.16,.1),(right,-.16,.1),(right,2.3,-5),(left,2.3,-5),.35)
    for step in range(14):
        front=1.34-step*.39
        box(3.73,4.72,-.22,(step+1)*.16,front,front-.39,.58 if step%3 else .55)
