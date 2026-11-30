"""Let a roadside attendant move an abandoned obstruction to a nearby curb."""
import math

from pnw.seattle_places import service_frontage
from pnw.vehicle_impact import Body,contact


def clear_lane(car,length,now,dt,ground,traffic,walls):
    bridges=getattr(car,'bridge_roads',None)
    if getattr(car,'garage_slot',None) or bridges and bridges.deck is not None:return None
    job=getattr(car,'recovery',None)
    if job is None:
        if now-getattr(car,'parked_at',now)<25:return None
        sn,cs=math.sin(car.heading),math.cos(car.heading)
        # Require a stopped driver facing this obstruction on the same level.
        y=ground(car.x,car.z)
        if not any(0<(car.x-b.x)*math.sin(b.heading)+(car.z-b.z)*math.cos(b.heading)<length+14
                   and abs((car.x-b.x)*math.cos(b.heading)-(car.z-b.z)*math.sin(b.heading))<2.
                   and abs(b.elevation-y)<2. and math.hypot(b.vx,b.vz)<.6 for b in traffic):return None
        ahead=car.x+sn*(length+9),car.z+cs*(length+9)
        curb,(nx,nz)=service_frontage(ahead)
        goal=curb[0]-1.05*nx,curb[1]-1.05*nz
        if curb==ahead or math.dist(goal,ahead)>14 or abs(ground(*goal)-y)>4:return None
        car.recovery=(now,(car.x,car.z),goal)
        job=car.recovery
    start,origin,goal=job
    if now-start<4:
        t=(now-start)/4
        dx,dz=math.sin(car.heading),math.cos(car.heading)
        door=origin[0]-1.45*dz,origin[1]+1.45*dx
        x,z=goal[0]+(door[0]-goal[0])*t,goal[1]+(door[1]-goal[1])*t
        return (0,x,ground(x,z),z,math.degrees(math.atan2(door[0]-goal[0],door[1]-goal[1])),
                (t*math.dist(goal,door)*12/1.35)%12,8190)
    dx,dz=goal[0]-car.x,goal[1]-car.z
    remaining=math.hypot(dx,dz)
    if remaining<.15:
        car.recovery=None
        car.parked_at=now
        return None
    fraction=min(1.,dt*2.2/remaining)
    x,z=car.x+dx*fraction,car.z+dz*fraction
    angle=math.atan2(dx,dz)
    heading=car.heading+max(-dt*.55,min(dt*.55,math.remainder(angle-car.heading,math.tau)))
    probe=Body(x,z,heading,0,0,0,1500,length,.95,elevation=ground(x,z))
    if any(abs(b.elevation-probe.elevation)<2. and contact(probe,b) for b in traffic):return None
    if any(w.contact(u,v,probe.elevation+.65,probe.radius) for u,v in probe.discs() for w in walls):
        car.recovery=None
        car.parked_at=now
        return None
    car.x,car.z,car.heading=x,z,heading
    return None
