"""Passenger trips requested through the field radio."""
import math
from pnw.river_camp import CAMP
from pnw.valley_link import project


def ease(t):
    t=max(0.,min(1.,t))
    return t*t*(3.-2.*t)


class Airlift:
    # Game time. Keep the hoist and final approach at human scale and
    # compress the cross-country part of the flight.
    title='Thun Field'
    HOIST=7.
    CRUISE=56.
    LANDING=9.

    def __init__(self):
        self.phase='walk'
        self.elapsed=0.
        self.skip=False

    def request(self,v):
        from pnw.field_trips import guide
        if v.party or v.travel_job:return
        v.radio_ride=self
        v.destination=v.path_search=None
        v.path_steps=[]
        v.gathering=v.cruise=v.trail.guiding=v.lens=v.binoculars=False
        v.zoom=1.
        v.photo_hint=''
        if math.dist(v.camera[:2],CAMP)>3:
            guide(v,'pickup at base camp',CAMP)
        else:self.pickup(v,*v.camera[:2])

    def pickup(self,v,x,z):
        from pnw.outings import HANGAR
        self.start=project(x,z)
        self.finish=(HANGAR[0],HANGAR[1]-45)
        dx,dz=(b-a for a,b in zip(self.start,self.finish))
        self.heading=math.atan2(dx,dz)
        self.distance=math.hypot(dx,dz)
        self.phase='hoist'
        self.spot=x,z
        self.altitude=v.walk_height(x,z)+85.
        v.destination=v.path_search=None
        v.path_steps=[]
        v.start_outing('helicopter')
        v.radio_ride=self

    def waiting(self):
        return self.phase=='hoist' and self.elapsed<self.HOIST and not self.skip

    def board(self,v):
        # Sample the regional DEM once. A single cruising level avoids
        # following each ridge and jumping when detailed tiles stream in.
        craft=v.glider
        craft.external=craft.motor=True
        self.phase='flight'
        self.elapsed=0.
        self.ceiling=max(self.altitude,600.+max(v.elevation(*self.point(i/256)) for i in range(257)))

    def point(self,f):
        return tuple(a+(b-a)*f for a,b in zip(self.start,self.finish))

    def advance(self,v,owner,dt):
        if self.phase=='walk':
            if math.dist((owner.x,owner.z),CAMP)<=.3:self.pickup(v,owner.x,owner.z)
            elif not (v.path_search or v.path_steps):
                v.radio_ride=None
                if not v.photo_hint.startswith('No dry route'):
                    v.photo_hint='Pickup canceled'
                    v.hint_until=v.age+4
            return
        self.elapsed+=dt
        if self.phase=='hoist':
            owner.x,owner.z=self.spot
            return
        craft=v.glider
        t=self.elapsed
        if self.skip or t>=self.CRUISE+self.LANDING:
            v.glider=v.radio_ride=None
            v.outing='hangar'
            owner.x,owner.z=self.finish
            owner.yaw,owner.pitch=0.,-.055
            owner.cancel_keys()
            v.photo_hint='Thun Field · walk up to a plane to board'
            v.hint_until=v.age+6
            return
        progress=ease((t-5.)/(self.CRUISE-5.))
        x,z=self.point(progress)
        ground=v.terrain_height(x,z)
        top=self.altitude+(self.ceiling-self.altitude)*ease(t/8.)
        # Descend toward the apron only over the last part of the trip.
        approach=ease((t-self.CRUISE+10.)/10.)
        height=top+(v.terrain_height(*self.finish)+94.-top)*approach
        clearance=max(94.,height-ground)*(1.-ease((t-self.CRUISE)/self.LANDING))
        craft.x,craft.z,craft.heading=x,z,self.heading
        craft.clearance=clearance
        craft.altitude=ground+clearance
        craft.speed=52.*math.sin(math.pi*progress)
        craft.look_yaw=math.remainder(craft.look_yaw+craft.look[0]*dt*2.4,math.tau)
        craft.look_pitch=max(-1.,min(1.,craft.look_pitch+craft.look[1]*dt*1.6))
        owner.x,owner.z,owner.yaw,owner.pitch=x,z,self.heading,.16

    def action(self,v):
        if self.phase=='walk':
            v.destination=v.path_search=v.radio_ride=None
            v.path_steps=[]
            v.photo_hint='Pickup canceled'
            v.hint_until=v.age+3.
        else:self.skip=True

    @property
    def button(self):
        return 'Cancel' if self.phase=='walk' else 'Skip flight'

    def draw(self,v,ink,width):
        if self.phase=='walk':
            label='Finding trail to pickup…' if v.path_search else f'Pickup at camp · {math.dist(v.camera[:2],CAMP):.0f} m'
            fraction=0.
        elif self.phase=='hoist':
            label='Boarding · Thun Field' if self.waiting() else 'Preparing flight…'
            fraction=0.
        else:
            left=math.dist(self.finish,v.camera[:2])
            label=f'Thun Field · {left/1000:.1f} km' if left>150 else 'Landing at Thun Field'
            fraction=1.-left/self.distance
        w=min(34,width-16)
        ink.fill((1,1,w,3),0x102831EB)
        ink.label(2,1.6,label[:w-2],0xFFF4DC)
        ink.fill((2,3.2,w-4,.22),0x436166FF)
        ink.fill((2,3.2,(w-4)*fraction,.22),0x72E1B7FF)

    def hoist(self,v,ground):
        # Hover above the canopy. Lift the camera along the rescue cable.
        t=self.elapsed
        reach=1.-ease(t/2.6)
        lift=ease((t-2.6)/4.4)
        yaw=self.heading
        sn,cs=math.sin(yaw),math.cos(yaw)
        x,z=self.spot
        hx,hz=x+sn*reach*44,z+cs*reach*44
        height=ground+54.+reach*15.+lift*31.
        actor=(20,hx,height,hz,math.degrees(yaw),(v.age*720)%360,0)
        eye=ground+1.4+lift*(height-ground-2.6)
        line=(hx,height+.35,hz,x,eye+.12+(height-eye)*reach,z)
        pitch=-math.atan2(height+1.-eye,reach*44+.4)
        pitch+=(.16-pitch)*ease((lift-.5)*2)
        return actor,line,(x,eye,z,yaw,pitch)


def taxi_stops():
    from pnw.pike_market import arrival
    from pnw.outings import HANGAR
    from pnw.seattle_places import arcade_origin
    return (('Pike Place','market',arrival(arcade_origin())[:2]),
            ('Thun Field','hangar',(HANGAR[0],HANGAR[1]-45)))


def taxi_trip(origin,stop,heading,title):
    from pnw.destination_search import route_choices
    from pnw.planned_trip import PlannedTrip
    # A pack for the wrong city can snap a request to a distant road.
    # Allow for the walk between the airport apron and its access road.
    for choice in route_choices(origin,stop,heading):
        trip=PlannedTrip(title,choice['points'],4.)
        if math.dist(origin,trip.route[0])<=300 and math.dist(stop,trip.route[-1])<=300:
            return trip
    raise ValueError('No local route')


class Taxi:
    def __init__(self,title,outing,stop):
        self.title,self.outing,self.stop=title,outing,stop
        self.phase='dispatch'
        self.skip=False

    def request(self,v):
        v.destination=None
        v.cruise=False
        v.photo_hint=''
        self.job=v.submit_asset(taxi_trip,v.camera[:2],self.stop,v.camera[2],self.title)
        v.radio_ride=self

    def waiting(self):
        return False

    def board(self,v):
        self.phase='taxi'
        v.road.actor_kind,v.road.paint=14,2
        v.road.overhead=True
        self.driver=v.road.autopilot

    def advance(self,v,owner,dt):
        if self.phase=='dispatch':
            if not self.job.done():return
            try:trip=self.job.result()
            except (OSError,ValueError):
                v.radio_ride=None
                v.photo_hint='No local taxi route · try fast travel on the radio'
                v.hint_until=v.age+6
                return
            self.phase='pickup'
            v.start_outing('car',trip=trip)
            v.radio_ride=self
        elif self.phase=='taxi' and (self.skip or self.driver.arrived):
            v.start_outing(self.outing)

    def action(self,v):
        if self.phase=='dispatch':
            self.job.cancel()
            v.radio_ride=None
        else:self.skip=True

    @property
    def button(self):
        return 'Cancel' if self.phase=='dispatch' else 'Skip ride'

    def draw(self,v,ink,width):
        label='Finding a route…' if self.phase=='dispatch' else 'Taxi pickup…'
        if self.phase=='taxi':
            if v.road.autopilot:label=f'Taxi to {self.title} · {math.dist(v.camera[:2],self.stop)/1000:.1f} km'
            else:label='Taxi stopped · Skip ride to finish'
        ink.fill((0,0,min(width-15,len(label)+2),2),0x102831EB)
        ink.label(1,.5,label[:width-17],0xFFF4DC)
