"""Geographic trails and continuous, optional field-radio flights."""
from functools import lru_cache
import math
from data_paths import rainier_cache

from pnw.terrain import location


def track(path,area=None):
    """Read bounded, data-only WGS84 tracks in the roaming world's projection."""
    points=[]
    with open(path,'rb') as f:
        while line:=f.readline(128):
            if len(line)>=128 or len(points)>=16384:
                raise ValueError('Trail exceeds size limit')
            lat,lon=map(float,line.split())
            if not (-85<lat<85 and -180<=lon<=180):
                raise ValueError('Invalid trail coordinate')
            if area is None:point=location('sound',lat,lon)
            else:
                west,south,east,north,width,depth,nx,nz=area
                if not (west<=lon<=east and south<=lat<=north):
                    raise ValueError('Trail leaves the selected terrain pack')
                def local(t,span,n):
                    edge=(n-1)/(2*n)
                    return span*max(-edge,min(edge,t-.5))
                point=local((lon-west)/(east-west),width,nx),local((lat-south)/(north-south),depth,nz)
            if points and math.dist(points[-1],point)>1500:
                raise ValueError('Disconnected trail')
            if not points or point!=points[-1]:points.append(point)
    if len(points)<2:raise ValueError('Missing trail')
    return tuple(points)


@lru_cache(maxsize=1)
def paradise():
    try:
        points=track(rainier_cache()/'cleaver.tsv')
        if (math.dist(points[0],location('sound',46.7901,-121.7373))>110 or
                math.dist(points[-1],location('sound',46.8529,-121.7605))>110):
            raise ValueError('Incomplete summit trail')
    except (OSError,ValueError):
        # Coarse game checkpoints for source-only/offline play. The map
        # builder replaces these with a connected chain of mapped paths.
        points=tuple(location('sound',lat,lon) for lat,lon in (
            (46.7901,-121.7373),(46.797,-121.735),(46.803,-121.732),
            (46.8088,-121.7266),(46.817,-121.725),(46.826,-121.73),
            (46.8354,-121.7324),(46.841,-121.73),(46.846,-121.734),
            (46.8495,-121.7425),(46.85,-121.752),(46.852,-121.759),
            (46.8529,-121.7605)))
    # Leave the final rope length for manual climbing.
    for n in range(len(points)-2,-1,-1):
        if math.dist(points[n],points[-1])>=70:
            return points[:n+1],points[-1]


def follow(v,points,title):
    v.path_steps=list(points)
    v.destination=points[0]
    v.path_name=title
    v.path_search=None
    v.trail.guiding=v.cruise=v.trail.free_look=False
    if v.outing!='terrain-pack':v.trip_roaming=True


def trail_options(v):
    if getattr(v,'outing',None)!='terrain-pack' or not v.camera or not v.world:return ()
    points=v.world[0].track
    if not points:return ()
    closest=min(range(len(points)),key=lambda i:math.dist(v.camera[:2],points[i]))
    if math.dist(v.camera[:2],points[closest])>5:return ()
    path=points[closest:] if closest<len(points)-1 else points[::-1]
    return (('Hike trail',path),('Ride trail',path))


class Charter:
    """Fly every leg, including takeoff and landing. No skip-to-end operation."""
    phase='flight'
    button='Take over'

    def __init__(self,v,stops):
        from pnw.light_craft import Helicopter
        self.stops=list(stops)
        self.title=self.stops[-1][0]
        self.index=0
        self.wait=0.
        self.departing=True
        craft=Helicopter(v.elevation)
        craft.x,craft.z,craft.heading=v.camera[:3]
        craft.altitude=v.terrain_height(craft.x,craft.z)
        craft.motor=craft.external=True
        v.glider=craft
        v.radio_ride=self
        v.outing='helicopter'
        v.trip_roaming=True
        v.destination=v.path_search=v.walk_bridges=None
        v.path_steps=[]
        v.trail.guiding=v.cruise=v.lens=v.binoculars=False
        v.zoom=1.
        self.remaining=math.dist(v.camera[:2],self.stops[0][1])

    def action(self,v):
        v.radio_ride=None
        v.glider.motor=False

    def advance(self,v,owner,dt):
        c=v.glider
        # Compress cruise time only. Substep so that even a late frame
        # cannot skip a checkpoint or overshoot the landing zone.
        budget=min(.25,dt)*(4 if self.departing or self.remaining<500 else 24)
        while budget>0:
            h=min(budget,.25)
            budget-=h
            _,(x,z)=self.stops[self.index]
            gap=math.hypot(x-c.x,z-c.z)
            target=math.atan2(x-c.x,z-c.z) if gap else c.heading
            turn=math.remainder(target-c.heading,math.tau)
            c.heading+=max(-h,min(h,turn))
            speed=0. if self.departing or abs(turn)>.01 else min(54.,math.sqrt(5*gap))
            c.speed=max(c.speed-3*h,min(speed,c.speed+3*h))
            if gap and abs(turn)<=.01:
                f=min(1.,h*c.speed/gap)
                u,w=c.x+(x-c.x)*f,c.z+(z-c.z)*f
                base=v.elevation.base
                if ((abs(u)>base.dx*(base.nx-1)/2 or abs(w)>base.dz*(base.nz-1)/2)
                        and v.elevation.grid_at(u,w) is base):
                    self.wait+=dt
                    if self.wait>30:
                        self.action(v)
                        c.speed=0.
                        v.photo_hint='No terrain ahead · holding here'
                        v.hint_until=v.age+8
                    break
                self.wait=0.
                c.x,c.z=u,w
            self.remaining=math.hypot(x-c.x,z-c.z)
            ground=v.terrain_height(c.x,c.z)
            if self.remaining<.01 and self.index+1<len(self.stops):
                self.index+=1
                c.speed=0.
                continue
            clearance=min(480.,self.remaining*.25) if self.index+1==len(self.stops) else 480.
            if self.departing:clearance=480.
            goal=ground+clearance
            for offset in (250,500,1000,2000):
                if offset>=self.remaining:break
                f=offset/self.remaining
                goal=max(goal,v.terrain_height(c.x+(x-c.x)*f,c.z+(z-c.z)*f)+clearance-offset*.14)
            c.altitude=max(ground,c.altitude-10*h,min(goal,c.altitude+14*h))
            c.clearance=c.altitude-ground
            if c.clearance>=350:self.departing=False
            if not self.departing and self.remaining<.01 and c.clearance<.01:
                v.glider=v.radio_ride=None
                v.outing='market'
                v.third_person=True
                owner.cancel_keys()
                break
        owner.x,owner.z,owner.yaw,owner.pitch=c.x,c.z,c.heading,.16 if v.glider else -.05

    def draw(self,v,ink,width):
        label=f'{self.stops[self.index][0]} · {self.remaining/1000:.1f} km'
        if self.wait:label='Waiting for terrain · '+label
        ink.label(1,6,label[:width-2],0xFFEDBF)
