"""Short contextual vaults and fixed escape ladders on low flat-roof buildings."""
import math
from functools import lru_cache
from pnw.street_furniture import nearby


def escape(points,ground,roof,face):
    # Put the ladder on a long wall with room for a landing inside the roof.
    signed=sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(points,points[1:]+points[:1]))
    a,b=max(zip(points,points[1:]+points[:1]),key=lambda edge:math.dist(*edge))
    length=math.dist(a,b)
    if length<8:return
    ux,uz=(b[0]-a[0])/length,(b[1]-a[1])/length
    nx,nz=(uz,-ux) if signed>0 else (-uz,ux)
    x,z=(a[0]+b[0])/2,(a[1]+b[1])/2
    bed=ground(x+nx,z+nz)
    if not 3<roof-bed<17:return
    def panel(l,r,low,high):
        vs=[(x+.30*nx+s*ux,y,z+.30*nz+s*uz) for s,y in ((l,low),(r,low),(r,high),(l,high))]
        face((vs[0],vs[1],vs[2],vs[0],vs[2],vs[3]),(.27,.29,.28),0.)
    for s in (-.35,.30):panel(s,s+.055,bed+.15,roof+.82)
    for k in range(1,int((roof-bed)/.32)+2):panel(-.35,.35,bed+k*.32,bed+k*.32+.055)
    return ((x+nx*.78,z+nz*.78,bed),(x-nx*.85,z-nz*.85,roof))


@lru_cache(maxsize=16)
def fence_segments(i,j):
    result=[]
    for kind,u,v,*tail in nearby(i*64+32,j*64+32,450):
        if kind!='fence':continue
        line=list(zip([u,*tail[::2]],[v,*tail[1::2]]))
        result.extend((a,b) for a,b in zip(line,line[1:]) if min(a[0],b[0])-2<=(i+1)*64 and max(a[0],b[0])+2>=i*64 and min(a[1],b[1])-2<=(j+1)*64 and max(a[1],b[1])+2>=j*64)
    return result


def vault(x,z,yaw,ground):
    for a,b in fence_segments(math.floor(x/64),math.floor(z/64)):
        dx,dz=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dz)
        if length<1:continue
        nx,nz=dz/length,-dx/length
        along=((x-a[0])*dx+(z-a[1])*dz)/length
        gap=(x-a[0])*nx+(z-a[1])*nz
        if not (0<along<length and .05<abs(gap)<1.6):continue
        sign=math.copysign(1.,gap)
        if sign*(math.sin(yaw)*nx+math.cos(yaw)*nz)>-.45:continue
        u,v=x-(gap+sign*.95)*nx,z-(gap+sign*.95)*nz
        bed=ground(x,z);end=ground(u,v)
        if abs(end-bed)<.6:return ((x,z,bed),(u,v,end))
