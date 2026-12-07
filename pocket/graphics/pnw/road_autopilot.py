"""Follow the player's selected driving directions using the ordinary car controls."""
import math


def projection(a,b,x,z):
    dx,dz=b[0]-a[0],b[1]-a[1]
    length=math.hypot(dx,dz)
    if not length:return a[0],a[1],0.
    t=max(0.,min(1.,((x-a[0])*dx+(z-a[1])*dz)/length**2))
    return a[0]+t*dx,a[1]+t*dz,(1.-t)*length


class RouteDriver:
    def __init__(self,route,x,z,heading,limit=8.):
        self.route=route
        self.limit=limit
        self.pickup=None
        self.remaining=[0.]*len(route)
        for i in range(len(route)-2,-1,-1):
            self.remaining[i]=self.remaining[i+1]+math.dist(route[i],route[i+1])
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
        turn_limit=self.limit/(1.+2.5*abs(angle)) if abs(angle)>.05 else self.limit
        target=min(turn_limit,math.sqrt(5.*clearance))
        steer=max(-1.,min(1.,angle*2.4))
        return steer,target
