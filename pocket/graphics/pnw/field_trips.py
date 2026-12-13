"""Local outings. Keep memories in the profile, walking and invitations in this session."""
from functools import lru_cache
import heapq
import math

from pnw.hiking import HikeMenu
from pnw.river_camp import CAMP,SUPPLIES
from pnw.river_walk import channel,hiking_segments,site

NEIGHBORS=('Rowan','Jules')
ROWAN,JULES=range(2)
# Stable profile flags for shared firsts.
FLOWERS,CAMPING,SUPPER,MEAL,CLIMB,HIKE=1,2,4,8,16,32
LOOKS=('Cranberry','Trail guide','City walker','Weekend hiker')
IDENTITIES=(2,1057,18764,23341)


class Circle:
    def __init__(self,record=None):
        if record is None:record=[0,0,0]
        if (not isinstance(record,list) or len(record)!=3 or
                any(type(n)!=int or not 0<=n<=255 for n in record) or record[0]>=len(LOOKS)):
            raise ValueError('Invalid outing record')
        self.look,*self.memories=record
        self.guest=self.last=None
        self.phase=0.

    def record(self):
        return [self.look,*self.memories]

    def remember(self,event):
        if self.guest is None:return False
        old=self.memories[self.guest]
        self.memories[self.guest]|=event
        return self.memories[self.guest]!=old

    def invite(self,index):
        self.last=None
        self.guest=index
        return NEIGHBORS[index]+' joined you' if index is not None else 'Heading home'

    def walker(self,view,x,z,yaw):
        from pnw.market_life import shopper
        i=self.guest
        if self.last is None or math.dist(self.last,(x,z))>7:
            # Arrive in sight, on the same side of walls and streams.
            self.last=None
            for turn in (.38,-.38,1.4,-1.4,math.pi):
                p=x+1.72*math.sin(yaw+turn),z+1.72*math.cos(yaw+turn)
                if not view.regional:
                    if max(map(abs,p))>1023 or channel().water_height(*p) is not None:continue
                else:
                    from pnw.vehicle_impact import walk_past_obstacles
                    layers=[w for w in view.wall_layers if w]
                    if math.dist(p,walk_past_obstacles((x,z),p,view.walk_height,layers))>.02:continue
                    if abs(view.walk_height(*p)-view.walk_height(x,z))>1.:continue
                self.last=p
                break
            if self.last is None:return
        a,b=self.last
        distance=math.dist(self.last,(x,z))
        moving=distance>1.8
        if moving:
            self.phase=(self.phase+(distance-1.8)*10)%12
            target=x+(a-x)*1.8/distance,z+(b-z)*1.8/distance
            if view.regional:
                from pnw.vehicle_impact import walk_past_obstacles
                layers=[w for w in view.wall_layers if w]
                target=walk_past_obstacles(self.last,target,view.walk_height,layers)
            elif channel().water_height(*target) is not None:target=self.last
            self.last=a,b=target
        return 0,a,view.walk_height(a,b),b,math.degrees(math.atan2(x-a,z-b)),self.phase if moving else 12.5,shopper(NEIGHBORS[i],i)


@lru_cache(maxsize=1)
def trail_cells():
    cells=set()
    for x,z,u,v,length in hiking_segments():
        for t in range(0,math.ceil(length),3):
            cells.add((round((x+u*t)/6),round((z+v*t)/6)))
    return cells


def route(start,end):
    """Incremental valley search. Prefer survey trails and reject water and steep steps."""
    field=site()[0]
    river=channel()
    if any(max(map(abs,p))>1024 or river.water_height(*p) is not None for p in (start,end)):return []
    trails=trail_cells()
    @lru_cache(maxsize=8192)
    def elevation(p):
        return field.height(*p) if river.water_height(*p) is None else None
    def clear(p,q):
        n=max(1,math.ceil(math.dist(p,q)/2))
        height=elevation(p)
        if height is None:return False
        for i in range(1,n+1):
            x,z=(a+(b-a)*i/n for a,b in zip(p,q))
            y=elevation((x,z))
            if y is None or abs(y-height)>.7*math.dist(p,q)/n:return False
            height=y
        return True
    if math.dist(start,end)<30 and clear(start,end):
        return [end]
    queue=[(0.,0.,start)]
    costs={start:0.}
    previous={start:None}
    for step in range(9000):
        if not queue:break
        if step%32==0:yield
        _,cost,p=heapq.heappop(queue)
        if cost!=costs[p]:continue
        if math.dist(p,end)<=9 and clear(p,end):
            path=[end]
            while p!=start:
                path.append(p)
                p=previous[p]
            return path[::-1]
        for dx,dz in ((6,0),(-6,0),(0,6),(0,-6),(6,6),(-6,-6),(-6,6),(6,-6)):
            q=p[0]+dx,p[1]+dz
            if max(map(abs,q))>1016:continue
            trail=(round(q[0]/6),round(q[1]/6)) in trails
            travel=cost+math.hypot(dx,dz)*(1. if trail else 1.42)
            if travel>=costs.get(q,math.inf) or not clear(p,q):continue
            travel+=abs(elevation(q)-elevation(p))*2
            if travel>=costs.get(q,math.inf):continue
            costs[q]=travel
            previous[q]=p
            heapq.heappush(queue,(travel+1.35*math.dist(q,end),travel,q))
    return []


def guide(v,name,point):
    v.destination=None
    v.trail.guiding=v.trail.free_look=v.cruise=False
    v.path_origin=v.camera[:2]
    v.path_name=name
    v.path_search=route(v.camera[:2],point)
    v.path_steps=[]


def guide_step(v,x,z):
    if v.path_search:
        if v.destination or math.dist(v.path_origin,(x,z))>.3:
            v.path_search=None
            return
        try:
            next(v.path_search)
            return
        except StopIteration as done:
            v.path_search=None
            v.path_steps=done.value
        if v.path_steps:v.destination=v.path_steps[0]
        else:
            v.photo_hint='No dry route found · try a closer waypoint'
            v.hint_until=v.age+5
            return
    if v.path_steps:
        if v.destination!=v.path_steps[0]:
            if v.destination is not None or math.dist(v.path_steps[0],(x,z))>.3:
                v.path_steps=[]
                return
            v.path_steps.pop(0)
        if not v.path_steps:
            v.photo_hint='Reached '+v.path_name+' · Explore for field radio'
            v.hint_until=v.age+4
            return
        v.destination=v.path_steps[0]


class FieldRadio(HikeMenu):
    def rows(self):
        v=self.view
        here=v.camera[:2]
        circle=v.career.circle
        if not v.regional:
            yield 'Walk to base camp', 'guide', CAMP
            needed=[(i,name,(x,z)) for i,(name,x,z) in enumerate(SUPPLIES) if not v.supplies&(1<<i)]
            if needed:
                i,name,p=min(needed,key=lambda entry:math.dist(entry[2],here))
                if math.dist(p,here)<=4.5:yield 'Gather '+name,'collect',i
                else:yield 'Camp supplies · walk to '+name,'gather',p
            elif not v.camp_built and math.dist(here,CAMP)<6:
                yield 'Build camp','collect',None
            yield 'Walk to trout bank','guide',(7.,7.)
            yield 'Walk to berry trail','guide',v.trail.target(*here)
            yield 'Mark a place on the valley map','map',None
            if v.path_steps or v.path_search:yield 'Stop walking','stop',None
            if math.dist(here,CAMP)<=8:
                if circle.guest is None:
                    for i,name in enumerate(NEIGHBORS):
                        if not circle.memories[i]:yield 'Meet '+name+' · hike together','meet',i
                yield 'Airlift to Thun Field · fast travel','ride','hangar'
            else:yield 'Airlift · walk to pickup at camp','guide',CAMP
            yield 'Rescue to base camp','rescue',None
        elif v.on_city_foot():
            yield 'Taxi to Pike Place · fast travel','ride','market'
            yield 'Ride to Thun Field · fast travel','ride','hangar'
            yield 'Transit · choose a stop','board',None
            from pnw.sandbox import outside
            if outside(v):
                from pnw.world_edits import closest
                tent=closest(v.career.edits,*here,('camp',),math.inf)
                if tent:
                    yield f'Pack tent · {tent.distance(*here):.0f} m','camp','pack camp'
                    if tent.distance(*here)<6:yield 'Camp supper','supper',None
                else:
                    tent='Pitch Rowan’s tent' if circle.guest==ROWAN else 'Pitch a tent ahead'
                    yield tent,'camp','pitch camp'
        if circle.guest is not None:
            name=NEIGHBORS[circle.guest]
            yield 'Say goodbye to '+name,'leave',None
            if not v.regional and v.tent and math.dist(here,CAMP)<8:
                yield 'Camp supper','supper',None
        for i,name in enumerate(NEIGHBORS):
            if circle.guest is None and circle.memories[i]:
                yield 'Invite '+name+' along','invite',i
        if not v.regional:yield 'Change walker · '+LOOKS[circle.look],'look',None
        yield 'Back','back',None

    def lines(self,width):
        v=self.view
        if v.travel_job:return ('Ride requested','Preparing your destination…')
        title='Pocket · Field radio'
        if v.career.circle.guest is not None:title+=' · with '+NEIGHBORS[v.career.circle.guest]
        return (title,*(r[0] for r in self.rows()),v.travel_error[:width])

    def tap_xy(self,x,y):
        from pnw.domestic import INDEX
        from pnw import world_edits
        v=self.view
        rows=list(self.rows())
        if v.travel_job or not 1<=int(y)<=len(rows):return True
        name,action,value=rows[int(y)-1]
        club=v.career.circle
        v.travel_error=''
        if action=='back':
            from pnw.outings import ExploreMenu
            v.notebook=ExploreMenu(v)
            return True
        if action=='look':
            v.notebook=WalkerMenu(v)
            return True
        if action=='map':
            from pnw.valley_map import ValleyMap
            v.notebook=ValleyMap(v)
            v.destination=None
            return True
        if action=='board':
            from pnw.outings import ExploreMenu
            v.notebook=ExploreMenu(v)
            v.notebook.group='Departure board'
            return True
        if action=='collect':
            v.camp_action(value)
            return False
        if action=='ride':
            v.start_outing(value)
            return True
        if action in ('guide','gather'):
            if action=='gather':v.gathering=True
            guide(v,name.split('to ')[-1],value)
            return False
        if action in ('stop','rescue'):
            v.path_search=v.destination=None
            v.path_steps=[]
            if action=='rescue':v.move_to_view(camp=True)
            return False
        if action=='camp':message=world_edits.build(v,value)
        elif action=='supper':
            h=v.career.household
            if club.guest!=ROWAN and not h.count('Camp stove'):message='Buy a camp stove · Outdoor supplies'
            elif not h.count('Trail mix'):message='Buy trail mix · Outdoor supplies'
            else:
                h.stock[INDEX['Trail mix']]-=1
                club.remember(SUPPER)
                v.stamina=1.
                v.career.save(v)
                message='Supper by the tent · stamina restored'
        else:
            message=club.invite(value)
            if value==ROWAN:message+=' · brought a tent and stove'
            if value==JULES:message+=' · climb together for route tips'
            if action=='meet':
                club.remember(HIKE)
                v.career.save(v)
        v.photo_hint=message
        v.hint_until=v.age+5
        return False


class WalkerMenu(HikeMenu):
    """Preview a live character in the valley before starting the walk."""
    def __init__(self,view):
        super().__init__(view)
        self.choice=view.career.circle.look
        self.boxes=[]

    def lines(self,width):
        return ('Choose your walker',LOOKS[self.choice],'Start walk')

    def menu_button(self,button):
        if button in (11,13):self.choice=(self.choice-1)%len(LOOKS)
        elif button in (12,14):self.choice=(self.choice+1)%len(LOOKS)
        elif button in (0,1):
            if button==0:
                self.view.career.circle.look=self.choice
                self.view.career.save(self.view)
            self.view.notebook=None
            self.view.photo_hint='Explore · Pocket field radio · Walk to base camp'
            self.view.hint_until=self.view.age+8

    def draw(self,ink,width,height):
        x=width/2
        ink.fill((x-14,1,28,2),0x112226EC)
        ink.label(x-9,1.5,'Choose your walker',0xFFF6DA)
        y=height-5.4
        self.boxes=[(x-14,y,5,2.3),(x+9,y,5,2.3),(x-9,y+2.4,18,2.3)]
        ink.fill((x-9,y,18,2.3),0x112226EE)
        text=LOOKS[self.choice]
        ink.label(x-len(text)/2,y+.65,text,0xFFD891)
        for box,label in zip(self.boxes,('<','>','Start walk')):ink.button(box,label)

    def tap_xy(self,x,y):
        from pnw.river_overlay import hit
        for box,button in zip(self.boxes,(13,14,0)):
            if hit(box,x+.5,y+.5):self.menu_button(button)
        return self.view.notebook is self
