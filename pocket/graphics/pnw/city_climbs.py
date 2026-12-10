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


def obstacle_vault(x,z,yaw,ground,layers,vehicles):
    """Find a short crossing with room for the walker above and beyond it.

    Vehicle tuples contain center, heading, half-length, half-width, base,
    roof height and whether the vehicle is stationary.
    """
    bed=ground(x,z)
    sn,cs=math.sin(yaw),math.cos(yaw)
    last_clear=None
    peak=bed
    crossed=False
    for step in range(26):
        d=step*.20
        u,v=x+d*sn,z+d*cs
        bottom=ground(u,v)
        if abs(bottom-bed)>.65:return None
        top=bottom
        for layer in layers:
            local_offset=layer.height_offset(u,v) if layer.height_offset else 0.
            for edge in layer.cells.get((math.floor(u/16),math.floor(v/16)),()):
                ax,az,dx,dz,low,high=edge[:6]
                site=layer.survey_sites.get(edge) if layer.height_offset else None
                offset=layer.height_offset(*site) if site else local_offset
                t=max(0.,min(1.,((u-ax)*dx+(v-az)*dz)/max(.0001,dx*dx+dz*dz)))
                low,high=layer.wall_limits(edge,t)
                if low+offset>bed+1.95 or high+offset<bed+.35:continue
                if math.hypot(u-ax-t*dx,v-az-t*dz)<.33:
                    top=max(top,high+offset)
        for cx,cz,heading,length,width,base,height,still in vehicles:
            dx,dz=u-cx,v-cz
            s,c=math.sin(heading),math.cos(heading)
            if abs(base-bed)<1. and abs(dx*c-dz*s)<width+.33 and abs(dx*s+dz*c)<length+.33:
                if not still:return None
                top=max(top,base+height)
        if top>bed+2.08:return None
        if top>bottom+.34:
            peak=max(peak,top)
            crossed=True
        elif crossed:
            # Leave a walking radius beyond the last obstructed sample.
            if last_clear is None:last_clear=d
            if d-last_clear>=.35:
                if any(layer.roof_height(u,v,peak+.10)>bottom+.20 for layer in layers):
                    return None
                # Check the entire raised path for overhead decks and ceilings.
                for i in range(step+1):
                    px,pz=x+.2*i*sn,z+.2*i*cs
                    for layer in layers:
                        for index in (layer.roofs,layer.pavement):
                            lid=layer.top_surface(index,px,pz,ceiling=peak+1.85)
                            if lid>peak+.10:return None
                return (x,z,bed),(u,v,bottom),'Vault',peak+.10
            continue
        elif d>=1.4:return None
        last_clear=None
    return None


def climb_position(start,end,kind,peak,t):
    if kind=='Vault':
        # Lift before crossing a vertical face, then lower on the far side.
        along=max(0.,min(1.,(t-.25)/.50))
        along=along*along*(3.-2.*along)
        lift=min(1.,t*4.,(1.-t)*4.)
        lift=lift*lift*(3.-2.*lift)
    else:
        along=t
        lift=0.
    x,z,y=(a+(b-a)*along for a,b in zip(start,end))
    return x,z,y+(peak-y)*lift
