"""Follow the player's selected driving directions using the ordinary car controls."""
import math


def projection(a,b,x,z):
    dx,dz=b[0]-a[0],b[1]-a[1]
    length=math.hypot(dx,dz)
    if not length:return a[0],a[1],0.
    t=max(0.,min(1.,((x-a[0])*dx+(z-a[1])*dz)/length**2))
    return a[0]+t*dx,a[1]+t*dz,(1.-t)*length


class RouteDriver:
    def __init__(self,route,x,z,heading):
        self.route=route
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
        route=self.route
        while True:
            a,b=route[self.leg:self.leg+2]
            u,v,left=projection(a,b,x,z)
            if math.hypot(x-u,z-v)>10:return None
            if left>1.6 or self.leg==len(route)-2:break
            self.leg+=1
        look=min(10.,4.+max(0.,speed)*.6)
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
        if i==len(route)-2:
            remaining=max(0.,look-ahead+left-1.)
            clearance=min(clearance,remaining)
            if remaining<.5 and speed<.35:return None
        target=min(8.,8./(1.+2.5*abs(angle)),math.sqrt(5.*max(0.,clearance)))
        steer=max(-1.,min(1.,angle*2.4))
        return steer,target
