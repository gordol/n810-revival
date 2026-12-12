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


def steering_lookahead(speed):
    return min(22.,4.+max(0.,speed)*.8)


class RouteDriver:
    home_offset=1.4

    def __init__(self,route,x,z,heading,limit=None,*,limits=None):
        self.route=route
        self.vehicle_max=False
        self.stop_deceleration=2.5
        self.arrived=False
        self.steering_geometry=None
        if limits is not None:
            self.limits=limits
        elif limit is not None:
            self.limits=[limit]*(len(route)-1)
        else:
            nodes=[(round(x,1),round(z,1)) for x,z in route]
            speeds=motorway_speeds()
            self.limits=[speeds.get(edge,8.) for edge in zip(nodes,nodes[1:])]
        # Propagate braking distance across short segments before a slower road.
        self.exit_speeds=[0.]*len(self.limits)
        self.corner_exits=[0.]*len(self.limits)
        self.bends=[0.]*len(self.limits)
        self.pickup=None
        self.lane_offset=self.home_offset
        self.lane_target=self.home_offset
        self.passing=False
        self.lane_check=0.
        self.pass_section=None
        self.continuing_lane=(None,0)
        self.deck_key=self.deck_hint=None
        self.merge_speed=math.inf
        self.remaining=[0.]*len(route)
        for i in range(len(route)-2,-1,-1):
            length=math.dist(route[i],route[i+1])
            self.remaining[i]=self.remaining[i+1]+length
            if i:
                a,b,c=route[i-1:i+2]
                incoming=math.atan2(b[0]-a[0],b[1]-a[1])
                outgoing=math.atan2(c[0]-b[0],c[1]-b[1])
                signed_turn=math.remainder(outgoing-incoming,math.tau)
                turn=abs(signed_turn)
                radius=min(length,math.dist(a,b))/max(.001,2.*math.sin(turn*.5))
                # Two long straight ways can meet at a tight junction. Bound
                # the turn by how far an arc can cut inside the mapped lanes.
                radius=min(radius,1.4/max(.0001,1.-math.cos(turn*.5)))
                self.bends[i-1]=math.tan(signed_turn*.5)
                self.corner_exits[i-1]=min(math.sqrt(3.*radius),math.sqrt(self.corner_exits[i]**2+5.*length))
                self.exit_speeds[i-1]=min(self.limits[i],math.sqrt(self.exit_speeds[i]**2+5.*length))
        # Join a nearby segment in the direction the car is facing. Once
        # engaged, advance in order so a crossing cannot skip a route leg.
        choices=[]
        pavement=None
        for i,(a,b) in enumerate(zip(route,route[1:])):
            if a==b:continue
            u,v,_=projection(a,b,x,z)
            gap=math.hypot(x-u,z-v)
            angle=math.atan2(b[0]-a[0],b[1]-a[1])
            if gap>32. or math.cos(heading-angle)<=.35:continue
            if gap>8.:
                # Only extend the capture range on the same mapped carriageway.
                from pnw.regional_roads import nearby
                if pavement is None:pavement=list(nearby(x,z,0.))
                sn,cs=math.sin(angle),math.cos(angle)
                for px,pz,dx,dz,l2,width in pavement:
                    if gap>width or abs(sn*dx+cs*dz)<.98*math.sqrt(l2):continue
                    cx,cz,_=projection((px,pz),(px+dx,pz+dz),u,v)
                    if math.hypot(cx-u,cz-v)<.6:break
                else:continue
            choices.append((gap,i))
        self.leg=min(choices)[1] if choices else None
        if choices and min(choices)[0]>8.:
            a,b=route[self.leg:self.leg+2]
            run=math.dist(a,b)
            self.lane_offset=self.lane_target=((x-a[0])*(b[1]-a[1])-(z-a[1])*(b[0]-a[0]))/run

    def mapped_deck(self,roads):
        key=(roads,self.leg)
        if self.deck_key!=key:
            self.deck_hint=roads.departure_deck(*self.route[self.leg:self.leg+2])
            self.deck_key=key
        return self.deck_hint

    @staticmethod
    def lateral_speed(speed):return min(1.3,.4+.05*abs(speed))

    def advance_lane(self,dt,speed):
        self.lane_check-=dt
        step=dt*self.lateral_speed(speed)
        self.lane_offset+=max(-step,min(step,self.lane_target-self.lane_offset))

    def turn_lookahead(self,left,speed):
        look=steering_lookahead(speed)
        bend=self.bends[self.leg]
        if not self.steering_geometry or not bend:return 0.,look
        wheelbase,lock=self.steering_geometry(self.corner_exits[self.leg])
        tangent=min(15.,abs(bend)*wheelbase/math.tan(lock))
        # Aim far enough into the receiving lane to round the corner.
        next_length=self.remaining[self.leg+1]-self.remaining[self.leg+2]
        return tangent,max(look,min(30.,left+next_length,2.*(tangent+bend*self.lane_offset)))

    def lane_ahead(self,x,z,reach,speed=0.):
        """Lane segments ahead, with distance measured from the center of the car."""
        lane=[]
        distance=0.
        u,v=x,z
        for i in range(self.leg,len(self.route)-1):
            a,b=self.route[i],self.route[i+1]
            dx,dz=b[0]-a[0],b[1]-a[1]
            length=math.hypot(dx,dz)
            if not length:continue
            # Follow the lateral offset used by the steering lookahead.
            ex,ez=b[0]+self.lane_offset*dz/length,b[1]-self.lane_offset*dx/length
            lateral=((u-a[0])*dz-(v-a[1])*dx)/length
            if not lane and abs(lateral-self.lane_offset)>.05:
                # Forecast the same near steering target as pure pursuit.
                # A long map edge must not stretch a lane change over blocks.
                along=((u-a[0])*dx+(v-a[1])*dz)/length
                lead=max(0.,along)+steering_lookahead(speed)
                if lead<length:
                    nx=a[0]+(lead*dx+self.lane_offset*dz)/length
                    nz=a[1]+(lead*dz-self.lane_offset*dx)/length
                    run=math.hypot(nx-u,nz-v)
                    if run>.1:
                        lane.append((u,v,(nx-u)/run,(nz-v)/run,run,0.))
                        distance=run
                        u,v=nx,nz
            lx,lz=ex-u,ez-v
            span=math.hypot(lx,lz)
            if span<.1 or lx*dx+lz*dz<=0.:continue
            lane.append((u,v,lx/span,lz/span,span,distance))
            distance+=span
            if distance>=reach:break
            u,v=ex,ez
        return lane

    def controls(self,x,z,heading,speed,traffic_speed):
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
            # Measure departure from the lane being steered. The outer lane
            # of a wide motorway can itself be over 10 m from the map line.
            run=math.dist(a,b)
            if run:
                nx,nz=(b[1]-a[1])/run,(a[0]-b[0])/run
                if math.hypot(x-u-self.lane_offset*nx,z-v-self.lane_offset*nz)>10:return None
            if self.leg==len(route)-2:break
            if left>1.6:
                if left>30. or not run:break
                c=route[self.leg+2]
                onward=math.dist(b,c)
                if not onward:break
                # An inside lane rounds the junction before reaching its node.
                # Hand off where the outgoing leg becomes the closer one.
                fx=(b[0]-a[0])/run+(c[0]-b[0])/onward
                fz=(b[1]-a[1])/run+(c[1]-b[1])/onward
                if (x-b[0])*fx+(z-b[1])*fz<=0.:break
            self.leg+=1
        remaining=left+self.remaining[self.leg+1]
        tangent,look=self.turn_lookahead(left,speed)
        limit=math.sqrt(self.corner_exits[self.leg]**2+5.*max(0.,left-tangent))
        if not self.vehicle_max:
            limit=min(limit,self.limits[self.leg],math.sqrt(self.exit_speeds[self.leg]**2+5.*left))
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
        # The clearance scan and steering follow the same lateral target.
        tx+=dx*min(left,ahead)+self.lane_offset*dz
        tz+=dz*min(left,ahead)-self.lane_offset*dx
        angle=math.remainder(math.atan2(tx-x,tz-z)-heading,math.tau)
        if remaining<1.5 and abs(speed)<.35:
            # The itinerary ends on a road centerline. A car finishes in its
            # selected lane, which may be several lanes away from that point.
            self.arrived=self.leg==len(route)-2 and math.hypot(tx-x,tz-z)<4.
            return None
        # Pure pursuit curvature depends on both bearing and lookahead distance.
        # Small corrections on a straight can be made at highway speed.
        # Pure pursuit assumes a forward target. After a spin, a waypoint
        # straight behind the car would otherwise request full speed ahead.
        if abs(angle)>math.pi/2:
            return math.copysign(1.,angle),min(2.5,traffic_speed,limit)
        curvature=2.*abs(math.sin(angle))/max(1.,math.hypot(tx-x,tz-z))
        turn_limit=math.sqrt(3./max(.001,curvature))
        target=min(limit,turn_limit,traffic_speed,math.sqrt(2*self.stop_deceleration*max(0.,remaining-1.)))
        steer=angle*2.4
        if self.steering_geometry:
            wheelbase,lock=self.steering_geometry(speed)
            steer=math.atan(wheelbase*math.copysign(curvature,angle))/lock
        steer=max(-1.,min(1.,steer))
        return steer,target
