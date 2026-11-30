"""Offline quay-crane and drayage cycle at the two modeled container berths."""
import math
from pnw.terrain import location


BERTHS=((47.5805,-122.3499,-.16),(47.2700,-122.4087,.77))


def ease(t):
    t=min(1.,max(0.,t))
    return t*t*(3.-2.*t)


def quay_cycle(seconds):
    """Return trolley offset, spreader height, truck position/yaw, and load owner."""
    t=seconds%120.
    u=-51.+67.*(ease((t-16)/17)-ease((t-48)/17))
    h=13.60+16.*ease((t-5)/11)-25.*ease((t-33)/10)+25.*ease((t-44)/10)-16.*ease((t-65)/11)
    owner='ship' if t<5 else 'crane' if t<43 else 'truck' if t<82 else 'yard'
    # The terminal tractor returns empty after a brief stop by the yard stacks.
    v=60.*(ease((t-46)/24)-ease((t-88)/24))
    # A loop rather than reversing the loaded rig down the apron.
    angle=math.pi*(ease((t-69)/9)+ease((t-108)/9))
    lane=16.+8.*(1.-math.cos(angle))
    v+=8.*math.sin(angle)
    return u,h,lane,v,angle,owner


def actors(x,z,age,ground):
    result=[]
    for i,(lat,lon,rotation) in enumerate(BERTHS):
        cx,cz=location('sound',lat,lon)
        if math.hypot(cx-x,cz-z)>1400:continue
        base=ground(cx,cz)
        c,s=math.cos(rotation),math.sin(rotation)
        def place(kind,u,h,v,yaw,pose,color):
            result.append((kind,cx+c*u-s*v,base+h,cz+s*u+c*v,
                           math.degrees(yaw-rotation),pose,color))
        seconds=age+53*i
        u,h,lane,v,yaw,owner=quay_cycle(seconds)
        place(32,u,h,0,0,39.-h,0)
        place(33,lane,.12,v,yaw,0,i)
        if owner=='truck':place(34,lane,2.,v,yaw,0,i)
        elif owner=='crane':place(34,u,h-2.60,0,0,0,i)
        elif owner=='ship':place(34,-51.,11.,0,0,0,i)
        else:
            # A yard hoist lifts clear of the trailer before the tractor departs.
            t=seconds%120.
            across=ease((t-88.)/12.)
            bottom=2.+6.*ease((t-82.)/6.)-2.9*ease((t-100.)/7.)
            place(34,32.+14.*across,bottom,60.-6.*across,math.pi,0,i)
    return result
