"""Street impact dynamics and timed medical transport on the local road network."""
import bisect
import math


# Local joint coordinates (height, forward) for a standing adult. Paired
# limbs share a sagittal plane but receive different impulses on impact.
REST=((.90,0),(1.41,0),(1.65,0),(.47,.02),(.09,0),(.47,.02),(.09,0),
      (1.13,0),(.85,.025),(1.13,0),(.85,.025))
PARENT=(0,0,1,0,3,0,5,1,7,1,9)
LENGTHS=tuple(math.dist(j,REST[p]) for j,p in zip(REST,PARENT))


def road_approach(station, point):
    """Route a nearby unit to the scene from the direction of its station."""
    from pnw.street_map import road_route
    distance = math.dist(station, point)
    fraction = min(1., 220. / max(1., distance))
    nearby = tuple(p + fraction * (s - p) for s, p in zip(station, point))
    route = road_route(nearby, point)
    if len(route) >= 2 and math.dist(route[-1], point) <= 45:
        return route
    return ()


class Casualty:
    def __init__(self,body,speed,heading,age):
        self.x,self.z,self.base=body.x,body.z,body.elevation
        self.heading,self.started=heading,age
        self.joints=[list(j) for j in REST]
        self.previous=[]
        for i,(h,f) in enumerate(REST):
            launch=min(5.,speed*.23)
            forward=min(14.,speed*.68)*(.60+h*.34)
            stagger=.16*launch*(1 if i in (3,4,7,8) else -1)
            self.previous.append([h-(launch+stagger)/60,f-forward/60])
        self.floor_samples={}
        self.steps=0
        self.response=None
        self.destination=None
        # Gameplay severity in metres per second. A coroner responds after assessment.
        self.fatal = speed >= 22.
        self.status = 'Medical response requested'

    def position(self,forward):
        return self.x+forward*math.sin(self.heading),self.z+forward*math.cos(self.heading)

    def advance(self,age,ground):
        target=min(180,max(0,int((age-self.started)*60)))
        while self.steps<target:
            for i,(h,f) in enumerate(self.joints):
                ph,pf=self.previous[i]
                self.previous[i]=[h,f]
                self.joints[i]=[h+(h-ph)*.994-9.81/3600,f+(f-pf)*.994]
            for _ in range(4):
                for i in range(1,len(REST)):
                    a=self.joints[PARENT[i]];b=self.joints[i]
                    dh,df=b[0]-a[0],b[1]-a[1]
                    scale=.5*(1-LENGTHS[i]/max(.001,math.hypot(dh,df)))
                    a[0]+=dh*scale;a[1]+=df*scale;b[0]-=dh*scale;b[1]-=df*scale
                for i,p in enumerate(self.joints):
                    station=round(p[1]*4)
                    if station not in self.floor_samples:
                        self.floor_samples[station]=ground(*self.position(station*.25))-self.base
                    floor=self.floor_samples[station]+(.16 if i<3 else .085)
                    if p[0]<floor:
                        p[0]=floor
                        self.previous[i][1]+=.43*(p[1]-self.previous[i][1])
            self.steps+=1

    def vehicle(self, at, returning, recovery, age, ground):
        air,route,lengths=self.response
        i=min(len(route)-2,max(0,bisect.bisect_right(lengths,at)-1))
        a,b=route[i:i+2]
        t=(at-lengths[i])/max(.001,lengths[i+1]-lengths[i])
        u,v=a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])
        bearing=math.atan2(b[0]-a[0],b[1]-a[1])+(math.pi if returning else 0.)
        yaw=math.degrees(bearing)
        if not air:
            u+=1.4*math.cos(bearing)
            v-=1.4*math.sin(bearing)
        clearance=min(65.,6.+(lengths[-1]-at)*.23) if air else .06
        return (20 if air else 60,u,ground(u,v)+clearance,v,yaw,
                (age*720)%360 if air else age%1,2 if recovery else 1)

    def service(self,age,ground):
        elapsed=age-self.started-6.
        if elapsed<0:return [],None,False
        point=self.position(self.joints[0][1])
        if self.response is None:
            from pnw.coastal_sites import nearest
            from pnw.street_map import road_route
            hospital=nearest('hospital',*point)
            self.destination=hospital[1]
            station=self.destination_point=hospital[2:4]
            route=road_route(station,point) if math.dist(station,point)<4200 else ()
            if len(route)<2 or math.dist(route[-1],point)>45:
                route=road_approach(station,point)
            air=not route
            if air:route=(nearest('helipad',*point)[2:4],point)
            lengths=[0.]
            for a,b in zip(route,route[1:]):lengths.append(lengths[-1]+math.dist(a,b))
            self.response=air,route,lengths
        air,route,lengths=self.response
        speed=49. if air else 12.
        inbound = min(lengths[-1], 600. if air else 240.)
        duration = inbound / speed
        approach = 4. if air else math.dist(route[-1],point)/1.55
        loading = 8. + 2*approach
        assessment = duration + approach + 8.
        coroner = self.fatal and elapsed >= assessment
        # The medical unit leaves after assessment. A separate recovery crew
        # approaches and loads the patient only for a fatal incident.
        if coroner:
            elapsed -= assessment
        leave = elapsed - duration - loading
        returning = leave > 0
        if leave > lengths[-1]/speed:
            self.status = ''
            return [],None,True
        at = max(0.,lengths[-1]-leave*speed) if returning else min(lengths[-1], lengths[-1]-inbound+elapsed*speed)
        unit = self.vehicle(at, returning, coroner, age, ground)
        _,u,y,v,yaw,_,_ = unit
        clearance = y-ground(u,v)
        actors = [unit]
        if coroner:
            medical_at = lengths[-1] - elapsed*speed
            if medical_at > 0:
                actors.append(self.vehicle(medical_at, True, False, age, ground))
        service = 'Coroner' if coroner else ('Air ambulance' if air else 'Ambulance')
        if returning:
            self.status = service+' transporting'+(' to '+self.destination if self.destination and not coroner else '')
        elif elapsed >= duration:
            self.status = service+' on scene'
        else:
            self.status = service+' en route'
        carried=None
        if elapsed>=duration and not returning:
            # Walk to the patient, treat on scene, then take them back to the van.
            t=elapsed-duration
            walk=min(1.,t/max(.01,approach),(loading-t)/max(.01,approach))
            mx=u+(point[0]-u)*walk;mz=v+(point[1]-v)*walk
            actors.append((0,mx+.6,ground(mx,mz)+(clearance*(1-walk) if air else 0.),mz,yaw,12.5 if walk>=1 else age*10%12,4386))
            if t>=approach+8:carried=(mx,ground(mx,mz)+(.85 if not air else clearance*(1-walk)+.3),mz)
        return actors,carried,returning
