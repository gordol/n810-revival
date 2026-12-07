"""Follow the player's selected driving directions using the ordinary car controls."""
from functools import lru_cache
import math

MPH_TO_MPS=.44704
HIGHWAY_EXTRA_MPH=10.


def highway_cruise(posted_mph):
    return (posted_mph+HIGHWAY_EXTRA_MPH)*MPH_TO_MPS


@lru_cache(maxsize=1)
def motorway_speeds():
    """Posted speeds for directed freeway edges in the street routing graph."""
    from pnw.seattle_places import freeway_data,freeway_lines
    speeds={}
    for (_,kind,tags,_),(_,_,points,_,_) in zip(freeway_data()['roads'],freeway_lines()):
        value,_,unit=tags.get('maxspeed','').partition(' ')
        if kind!='motorway' or unit!='mph' or not value.isdecimal():continue
        cruise=highway_cruise(int(value))
        nodes=[(round(x,1),round(z,1)) for x,z in points]
        for a,b in zip(nodes,nodes[1:]):speeds[a,b]=cruise
    return speeds


def projection(a,b,x,z):
    dx,dz=b[0]-a[0],b[1]-a[1]
    length=math.hypot(dx,dz)
    if not length:return a[0],a[1],0.
    t=max(0.,min(1.,((x-a[0])*dx+(z-a[1])*dz)/length**2))
    return a[0]+t*dx,a[1]+t*dz,(1.-t)*length


class RouteDriver:
    def __init__(self,route,x,z,heading,limit=None):
        self.route=route
        if limit is not None:
            self.limits=[limit]*(len(route)-1)
        else:
            nodes=[(round(x,1),round(z,1)) for x,z in route]
            speeds=motorway_speeds()
            self.limits=[speeds.get(edge,8.) for edge in zip(nodes,nodes[1:])]
        # Propagate braking distance across short segments before a slower road.
        self.exit_speeds=[0.]*len(self.limits)
        self.pickup=None
        self.remaining=[0.]*len(route)
        for i in range(len(route)-2,-1,-1):
            length=math.dist(route[i],route[i+1])
            self.remaining[i]=self.remaining[i+1]+length
            if i:
                self.exit_speeds[i-1]=min(self.limits[i],math.sqrt(self.exit_speeds[i]**2+5.*length))
        # Join a nearby segment in the direction the car is facing. Once
        # engaged, advance in order so a crossing cannot skip a route leg.
        choices=[]
        for i,(a,b) in enumerate(zip(route,route[1:])):
            if a==b:continue
            u,v,_=projection(a,b,x,z)
            gap=math.hypot(x-u,z-v)
            angle=math.atan2(b[0]-a[0],b[1]-a[1])
            if gap<=8 and math.cos(heading-angle)>.35:choices.append((gap,i))
        self.leg=min(choices)[1] if choices else None

    def controls(self,x,z,heading,speed,clearance):
        if self.pickup:
            # The test stages a stopped car directly behind the rear lift.
            # Stop reversing at the bumper even if the cable cannot attach.
            from pnw.traffic import BODY_SIZE
            car=self.pickup
            behind=(x-car.x)*math.sin(heading)+(z-car.z)*math.cos(heading)
            gap=behind-2.75-BODY_SIZE[car.actor_kind][0]
            return 0., -min(1.2,max(0.,gap-.4))
        route=self.route
        while True:
            a,b=route[self.leg:self.leg+2]
            u,v,left=projection(a,b,x,z)
            if math.hypot(x-u,z-v)>10:return None
            if left>1.6 or self.leg==len(route)-2:break
            self.leg+=1
        remaining=left+self.remaining[self.leg+1]
        limit=min(self.limits[self.leg],math.sqrt(self.exit_speeds[self.leg]**2+5.*left))
        look=min(22.,4.+max(0.,speed)*.8)
        ahead=look
        i=self.leg
        tx,tz=u,v
        while ahead>left and i<len(route)-2:
            ahead-=left
            i+=1
            tx,tz=route[i]
            left=math.dist(route[i],route[i+1])
        a,b=route[i:i+2]
        length=math.dist(a,b)
        if length==0:return None
        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
        # Aim inside the right-hand travel lane, including at the final curb.
        tx+=dx*min(left,ahead)+1.4*dz
        tz+=dz*min(left,ahead)-1.4*dx
        angle=math.remainder(math.atan2(tx-x,tz-z)-heading,math.tau)
        clearance=max(0.,clearance-2.)
        if remaining<1.5 and abs(speed)<.35:return None
        clearance=min(clearance,max(0.,remaining-1.))
        turn_limit=limit/(1.+2.5*abs(angle)) if abs(angle)>.05 else limit
        target=min(turn_limit,math.sqrt(5.*clearance))
        steer=max(-1.,min(1.,angle*2.4))
        return steer,target
