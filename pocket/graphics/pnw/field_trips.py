"""Local outings. Keep memories in the profile, walking and invitations in this session."""
from functools import lru_cache
import heapq
import math

from pnw.hiking import HikeMenu
from pnw.river_camp import CAMP,SUPPLIES
from pnw.river_walk import channel,hiking_segments,site

NEIGHBORS=('Rowan','Jules')
ROWAN,JULES=range(2)
PERSONALITIES=('Rowan, a patient camper who identifies birds by ear and experiments with camp recipes',
               'Jules, a playful climber who thinks in puzzles and quietly cheers on beginners')
# Stable profile flags for shared firsts.
FLOWERS,CAMPING,SUPPER,MEAL,CLIMB,HIKE=1,2,4,8,16,32
PRACTICE,RIDE=64,128
MEMORIES={FLOWERS:'getting flowers',CAMPING:'pitching a tent',SUPPER:'sharing a camp supper',
          MEAL:'eating together at home',CLIMB:'topping out at the gym',HIKE:'hiking at Rainier',
          PRACTICE:'solving a climbing puzzle',RIDE:'taking a road trip'}
LOOKS=('Cranberry','Trail guide','City walker','Weekend hiker')
IDENTITIES=(2,1057,18764,23341)


class Circle:
    def __init__(self,record=None):
        if record is None:record=[0,0,0]
        if (not isinstance(record,list) or len(record)!=3 or
                any(type(n)!=int or not 0<=n<=255 for n in record) or record[0]>=len(LOOKS)):
            raise ValueError('Invalid outing record')
        self.look,*self.memories=record
        self.guest=self.last=self.cooking=None
        self.phase=0.
        self.last_walk=None
        self.offer=None
        self.next_offer=75.
        self.round=0
        self.ride_start=None

    def record(self):
        return [self.look,*self.memories]

    def remember(self,event):
        if self.guest is None:return False
        old=self.memories[self.guest]
        self.memories[self.guest]|=event
        return self.memories[self.guest]!=old

    def invite(self,index):
        self.last=self.cooking=None
        self.offer=self.ride_start=None
        self.next_offer=150.
        self.guest=index
        return NEIGHBORS[index]+' joined you' if index is not None else 'Heading home'

    def shared(self):
        if self.guest is None:return ()
        return tuple(label for flag,label in MEMORIES.items() if self.memories[self.guest]&flag)

    def update(self,v,elapsed):
        # Only count free time on foot. Invitations never take focus, start
        # travel or change a destination until the player accepts.
        if self.guest is not None:
            if self.cooking:
                note=self.cooking.advance(v,self,max(0.,min(.25,elapsed)))
                if note:
                    self.cooking=None
                    v.photo_hint=NEIGHBORS[self.guest]+' · '+note
                    v.hint_until=v.age+5
            if not v.road or not v.road.has_cabin:self.ride_start=None
            elif self.ride_start is None:self.ride_start=v.camera[:2]
            elif math.dist(self.ride_start,v.camera[:2])>150 and self.remember(RIDE):v.career.save(v)
            return
        if (not any(self.memories) or v.party or v.travel_job or v.radio_ride or v.scout
                or v.street.partner or v.destination or v.path_search or v.path_steps or v.cruise
                or v.career.mission or (v.regional and not v.on_city_foot())):return
        self.next_offer-=max(0.,elapsed)
        if self.next_offer>0:return
        if self.offer:
            self.defer()
            return
        friends=[i for i,bits in enumerate(self.memories) if bits]
        i=friends[self.round%len(friends)]
        self.propose(v,i,self.round//len(friends))
        self.round+=1

    def propose(self,v,i,turn):
        # The conversation and the radio use the same playable suggestion.
        if i==JULES:plan='Pocket climbing'
        elif not v.regional:
            at_camp=math.dist(v.camera[:2],CAMP)<5
            trout=math.dist(v.camera[:2],(7.,7.))<5
            plan='Trout bank walk' if at_camp or (not trout and (turn%2 or v.camp_built)) else 'Base camp hike'
        else:plan='Camping trip'
        self.offer=i,plan
        self.next_offer=90.
        v.photo_hint=f'{NEIGHBORS[i]} · {plan} · Explore → Pocket field radio'
        v.hint_until=v.age+8.
        return plan

    def defer(self):
        self.offer=None
        self.next_offer=240.

    def join(self,v):
        i,plan=self.offer
        if self.guest==i:self.defer()
        else:self.invite(i)
        if plan=='Pocket climbing':
            from pnw.bouldering import Climb
            v.notebook=None
            v.pause_game()
            v.notebook.game=Climb(v)
            return True
        if plan=='Camping trip':
            v.photo_hint='Rowan brought gear · find a clearing and use the radio'
            v.hint_until=v.age+7
        else:guide(v,plan,CAMP if plan=='Base camp hike' else (7.,7.))
        return False

    @property
    def appearance(self):
        from pnw.market_life import shopper
        if self.guest is not None:return shopper(NEIGHBORS[self.guest],self.guest)

    def walker(self,view,x,z,yaw):
        if self.cooking and self.last:
            a,b=self.last
            # Blend a shallow reach with the standing pose while preparing food.
            pose=self.phase if self.cooking.moving else 14.36-.31*math.cos(self.cooking.prep*7.54)
            return 0,a,view.walk_height(a,b),b,self.cooking.heading,pose,self.appearance
        book=getattr(getattr(view,'career',None),'fieldbook',None)
        if book and book.crew and book.crew.pose:
            a,b,angle,phase=book.crew.pose
            return 0,a,view.walk_height(a,b),b,math.degrees(angle),phase,self.appearance
        if self.last is None or math.dist(self.last,(x,z))>7:
            # Arrive in sight, on the same side of walls and streams.
            self.last=None
            distances=(1.72,.91) if self.cooking else (1.72,)
            turns=(1.36,-1.36,.38,-.38,math.pi) if book and book.nearby(view) else (.38,-.38,1.4,-1.4,math.pi)
            for gap,turn in ((d,t) for d in distances for t in turns):
                p=x+gap*math.sin(yaw+turn),z+gap*math.cos(yaw+turn)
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
        # Join the player for supper. Approach on the nearer side of the
        # hearth and leave space in front of the shelter for the player.
        now=getattr(view,'age',0.)
        elapsed=0. if self.last_walk is None else min(.25,max(0.,now-self.last_walk))
        self.last_walk=now
        if book and book.meal and book.camp and book.nearby(view,5)==book.camp:
            o=book.camp.frame
            u,d=o.local(a,b)
            if d<-1.:
                tx,tz=o.point(.92 if u>=0 else -.92,-1.88)
                distance=math.dist(self.last,(tx,tz))
                step=min(distance,elapsed*1.65)
                if step>.001:
                    a+=step*(tx-a)/distance
                    b+=step*(tz-b)/distance
                    self.phase=(self.phase+step*10)%12
                    self.last=a,b
                facing=(tx,tz) if distance>.04 else (x,z)
                return (0,a,view.walk_height(a,b),b,math.degrees(math.atan2(facing[0]-a,facing[1]-b)),
                        self.phase if distance>.04 else 12.5,self.appearance)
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
        return 0,a,view.walk_height(a,b),b,math.degrees(math.atan2(x-a,z-b)),self.phase if moving else 12.5,self.appearance


@lru_cache(maxsize=1)
def trail_cells():
    cells=set()
    for x,z,u,v,length in hiking_segments():
        for t in range(0,math.ceil(length),3):
            cells.add((round((x+u*t)/6),round((z+v*t)/6)))
    return cells


def route(start,end,obstacles=()):
    """Incremental valley search. Prefer survey trails and reject water and steep steps."""
    field=site()[0]
    river=channel()
    if any(max(map(abs,p))>1024 or river.water_height(*p) is not None for p in (start,end)):return []
    trails=trail_cells()
    @lru_cache(maxsize=8192)
    def elevation(p):
        return field.height(*p) if river.water_height(*p) is None else None
    def clear(p,q):
        for x,z,r in obstacles:
            dx,dz=q[0]-p[0],q[1]-p[1]
            t=min(1.,max(0.,((x-p[0])*dx+(z-p[1])*dz)/max(.0001,dx*dx+dz*dz)))
            if math.hypot(p[0]+t*dx-x,p[1]+t*dz-z)<r:return False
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


def guide(v,name,point,obstacles=()):
    v.destination=None
    v.trail.guiding=v.trail.free_look=v.cruise=False
    v.path_origin=v.camera[:2]
    v.path_name=name
    v.path_search=route(v.camera[:2],point,obstacles)
    v.path_steps=[]


OCTOPUS='Investigate the eight-arm rumour'


def guide_step(v,x,z,owner=None):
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
            if owner and v.path_name==OCTOPUS and v.perch:
                from pnw.river_camp import perch_subject
                _,px,py,pz,_=perch_subject(v)
                dx=px-x
                owner.yaw=math.atan2(dx,pz-z)
                owner.pitch=-math.atan2(py-v.terrain_height(x,z)-1.25,
                                        math.hypot(dx,pz-z))
                v.photo_hint='Eight arms · one tree · see the guidebook'
                v.hint_until=v.age+5
                return
            if owner and v.path_name=='Work site':
                owner.yaw,owner.pitch=v.career.fieldbook.look
                return
            if v.path_name=='Approach clearing':
                v.photo_hint='Fieldcraft · choose the next leg or walk around obstacles'
                v.hint_until=v.age+5
                return
            if owner and v.path_name=='Scout clearing':
                owner.yaw=v.career.fieldbook.scout_yaw
                owner.pitch=.2
                v.photo_hint='Level ground · Fieldcraft → Mark a clearing'
                v.hint_until=v.age+5
                return
            if owner and v.path_name in ('Field camp','Field trail'):
                b=v.career.fieldbook
                if v.path_name=='Field camp':
                    p=b.nearby(v)
                    if p:owner.yaw=p.yaw
                    owner.pitch=.16
                elif b.camp:
                    owner.yaw=b.bearing
                    owner.pitch=.62
                    if b.proof==2:
                        tx,tz=b.point(40)
                        owner.pitch=math.atan2(v.walk_height(x,z)+1.-v.walk_height(tx,tz),10.)
                return
            j=v.career.journal
            if owner and j.watch and v.path_name=='camp':
                owner.yaw=math.atan2(CAMP[0]-x,CAMP[1]-z)
                owner.pitch=.245
            if owner and j.watch and j.watch.target(j.stage):
                from pnw.night_watch import HIDES
                key=j.watch.target(j.stage)
                if math.dist((x,z),HIDES[key][1])<1:
                    for animal,px,py,pz,_ in v.subjects:
                        if animal==key:
                            owner.yaw=math.atan2(px-x,pz-z)
                            owner.pitch=math.atan2(v.frame_camera[0][1]-py,math.hypot(px-x,pz-z))
                            break
            if j.trip and v.hint_until>v.age:return
            v.photo_hint='Reached '+v.path_name+' · Explore for field radio'
            v.hint_until=v.age+4
            return
        v.destination=v.path_steps[0]


class FieldRadio(HikeMenu):
    yard_open=False
    field_open=False
    journal_open=False

    def rows(self):
        v=self.view
        here=v.camera[:2]
        circle=v.career.circle
        if self.yard_open:
            from pnw import homestead
            for label,action in homestead.rows(v):yield label,'yard',action
            yield 'Back','radio',None
            return
        if self.field_open:
            for label,action in v.career.fieldbook.rows(v):
                yield label,'field',action
            yield 'Back','radio',None
            return
        if self.journal_open:
            yield from v.career.journal.rows(v)
            return
        if circle.offer:
            i,plan=circle.offer
            yield f'Join {NEIGHBORS[i]} · {plan}','join',None
            yield 'Maybe later','defer',None
        if not v.regional:
            if not v.party:yield 'Request airlift to Thun Field','airlift',None
            if v.tent and math.dist(here,CAMP)<6:yield 'Camp kitchen','kitchen',None
            yield 'Walk to base camp', 'guide', CAMP
            needed=[(i,name,(x,z)) for i,(name,x,z) in enumerate(SUPPLIES) if not v.supplies&(1<<i)]
            if needed:
                i,name,p=min(needed,key=lambda entry:math.dist(entry[2],here))
                if math.dist(p,here)<=4.5:yield 'Gather '+name,'collect',i
                else:yield 'Camp supplies · walk to '+name,'gather',p
            elif not v.camp_built and math.dist(here,CAMP)<6:
                yield 'Build camp','collect',None
            if getattr(v,'perch',None):
                x,z=v.perch
                yield OCTOPUS,'guide',(x+3.8,z)
            yield 'Walk to trout bank','guide',(7.,7.)
            yield 'Walk to berry trail','guide',v.trail.target(*here)
            yield 'Mark a place on the valley map','map',None
            if v.path_steps or v.path_search:yield 'Stop walking','stop',None
            if math.dist(here,CAMP)<=8:
                if circle.guest is None:
                    for i,name in enumerate(NEIGHBORS):
                        if not circle.memories[i]:yield 'Meet '+name+' · hike together','meet',i
            yield 'Rescue to base camp','rescue',None
        elif v.outing=='hoh' and v.perch:
            x,z=v.perch
            yield OCTOPUS,'rainforest',(x+3.8,z)
        elif v.on_city_foot():
            from pnw.destination_search import router_available
            from pnw.radio_rides import taxi_stops
            if router_available() and not (v.riding or v.scout or v.roof_level is not None or v.needle_deck):
                for stop in taxi_stops():
                    if math.dist(here,stop[2])>350:
                        yield 'Taxi to '+stop[0]+' · ride along','taxi',stop
            yield 'Pike Place · fast travel','ride','market'
            yield 'Thun Field · fast travel','ride','hangar'
            yield 'Transit · choose a stop','board',None
            from pnw.sandbox import outside
            if outside(v):
                from pnw.world_edits import closest
                tent=closest(v.career.edits,*here,('camp',),math.inf)
                if tent:
                    yield f'Pack tent · {tent.distance(*here):.0f} m','camp','pack camp'
                    if tent.distance(*here)<=6:
                        yield 'Camp kitchen','kitchen',None
                        yield 'Camp supper · trail mix','supper',None
                else:
                    tent='Pitch Rowan’s tent' if circle.guest==ROWAN else 'Pitch a tent ahead'
                    yield tent,'camp','pitch camp'
        if circle.guest is not None:
            name=NEIGHBORS[circle.guest]
            if v.sound and v.street.companion:
                yield 'Talk with '+name,'talk',None
            yield 'Say goodbye to '+name,'leave',None
            if not v.regional and v.tent and math.dist(here,CAMP)<8:
                yield 'Camp supper','supper',None
        for i,name in enumerate(NEIGHBORS):
            if circle.guest is None and circle.memories[i]:
                yield 'Invite '+name+' along','invite',i
        if not v.party and not getattr(getattr(v.career,'fieldbook',None),'camp',None):yield 'Expeditions','trips',None
        from pnw.fieldcraft import available
        if hasattr(v.career,'fieldbook') and available(v):
            yield 'Fieldcraft · camp & trails','fieldcraft',None
            from pnw import homestead
            if v.career.fieldbook.crew or homestead.carrying(v) or homestead.local(v):yield 'Homestead · woodlot & cabin','yard_menu',None
        if not v.regional:yield 'Change walker · '+LOOKS[circle.look],'look',None
        yield 'Back','back',None

    def lines(self,width):
        v=self.view
        if v.travel_job:return ('Ride requested','Preparing your destination…')
        if self.yard_open:
            from pnw import homestead
            title=homestead.title(v)
            return (title[:width-2],*(r[0][:width-2] for r in self.rows()))
        if self.field_open:
            b=v.career.fieldbook
            title=f'Fieldcraft · {b.wood} poles · craft {b.craft} · growing {b.growing} · tracking {b.tracking} · endings {b.awards.bit_count()}/3'
            return (title[:width-2],*(r[0][:width-2] for r in self.rows()))
        if self.journal_open:
            from pnw.expeditions import TITLES
            journal=v.career.journal
            title=(TITLES[journal.trip]+' · '+journal.hint(v))[:width-2] if journal.trip else 'Expeditions'
            return (title,*(r[0][:width-2] for r in self.rows()))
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
        if action=='yard':
            from pnw import homestead
            v.photo_hint=homestead.select(v,value)
            v.hint_until=v.age+5
            return False
        if action in ('fieldcraft','yard_menu','radio'):
            self.yard_open=action=='yard_menu'
            self.field_open=action=='fieldcraft'
            self.selected_row=None
            return True
        if action=='field':
            v.photo_hint=v.career.fieldbook.select(v,value)
            v.hint_until=v.age+5
            return False
        if action in ('trips','return'):
            self.journal_open=action=='trips'
            self.selected_row=None
            return True
        if self.journal_open:
            if action=='log':return True
            v.career.journal.select(v,action,value)
            return False
        if action=='join':return club.join(v)
        if action=='defer':
            club.defer()
            return True
        if action=='talk':
            if v.street.begin_companion(club):
                v.destination=v.path_search=None
                v.path_steps=[]
                v.cruise=False
            else:
                v.photo_hint='Wait for your friend to catch up'
                v.hint_until=v.age+4.
            return False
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
        if action=='airlift':
            from pnw.radio_rides import Airlift
            Airlift().request(v)
            return False
        if action=='taxi':
            from pnw.radio_rides import Taxi
            Taxi(*value).request(v)
            return False
        if action=='ride':
            v.start_outing(value)
            return True
        if action=='rainforest':
            v.path_search=None
            v.path_name=OCTOPUS
            v.path_steps=[value]
            v.destination=value
            v.trail.guiding=v.trail.free_look=v.cruise=False
            return False
        if action in ('guide','gather'):
            if action=='gather':v.gathering=True
            guide(v,name.split('to ')[-1],value)
            return False
        if action in ('stop','rescue'):
            v.path_search=v.destination=None
            v.path_steps=[]
            if action=='rescue':v.move_to_view(camp=True)
            return False
        if action=='kitchen':
            from pnw.domestic import LifeMenu
            v.notebook=LifeMenu(v,camp=True)
            return True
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
            if v.career.fieldbook.camp:
                v.career.fieldbook.friend=value if value is not None else -1
                v.career.save(v)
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
            self.view.photo_hint='Explore · Pocket field radio · Request airlift or hike'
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
