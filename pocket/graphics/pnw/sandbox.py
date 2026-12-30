"""Local game controls. Input selects a finite action, never an interpreter."""
import math

from pnw import world_edits as edits
from pnw.weather import WEATHER,SEASONS,TIMES,front

VEHICLES=('sports-car','pickup','electric','beetle','atv','dirt-bike','dune-buggy','golf-cart','bicycle','scooter','motorcycle')
TABS={
    'Player':('god','money 10000','money 100000','repair','fuel','where','help'),
    'Spawn':tuple('spawn '+kind for kind in VEHICLES),
    'World':('time day','time dusk','time night','time cycle','weather clear','weather fog',
             'weather rain','weather snow','season summer','season autumn','season winter','season spring'),
    'Build':('buy lot','inspect','build next','home','rebuild',*edits.UPGRADES,*('paint '+c for c in edits.FINISHES),'reset'),
    'Decor':(*('place '+k for k in edits.PRICES),'remove')
}
HELP='Type a command or select a preset · arrows browse · Enter runs · Esc closes'


def outside(view):
    return (view.camera and not view.riding and view.on_city_foot() and view.neighborhood and not view.scout
            and not (view.neighborhood.room and view.neighborhood.room.contains(*view.camera[:2]))
            and not (getattr(view.neighborhood,'home',None) and view.neighborhood.home.contains(*view.camera[:2]))
            and not view.door_transition and not view.needle_deck
            and view.roof_level is None and not view.climb_trip
            and getattr(view.walk_bridges,'deck',None) in (None,-1))


def spawn(view,kind):
    from pnw.outings import StreetRide
    from pnw.garage import blocked
    from pnw.inland_water import wet
    from pnw.regional_scenery import inside_building
    if kind not in VEHICLES:return 'Choose a vehicle from Spawn'
    if not outside(view) or edits.inside(view.career.edits,*view.camera[:2]):
        return 'Stand outdoors at ground level first'
    if sum(getattr(c,'sandbox_spawn',False) for c in view.parked_cars)>=12:return 'Spawn limit reached for this outing'
    x,z,yaw=view.camera[:3]
    car=StreetRide(kind,planned=True)
    car.heading=car.chase_heading=yaw
    car.assist=False
    car.delivery_goal=None
    car.sandbox_spawn=True
    west,east,south,north=view.movement_bounds()
    hood=view.neighborhood
    for angle in (0.,.75,-.75,1.57,-1.57,2.36,-2.36,math.pi):
        car.x=x+4.4*math.sin(yaw+angle)
        car.z=z+4.4*math.cos(yaw+angle)
        if not (west+3<car.x<east-3 and south+3<car.z<north-3):continue
        def unsafe(t):
            u,v=car.x+t*math.sin(yaw),car.z+t*math.cos(yaw)
            return (wet(u,v) or edits.inside(view.career.edits,u,v) or abs(view.terrain_height(u,v)-view.walk_height(x,z))>1.4
                    or inside_building(hood.scenery_path,hood.optic_revision,u,v))
        if any(unsafe(t) for t in (0.,2.,-2.)) or blocked(view,car.actor_kind,car):continue
        view.parked_cars.append(car)
        return f'{kind} parked nearby · resume and press E to enter'
    return 'No safe space nearby · step into a clearing'


def execute(v,line):
    line=' '.join(line.lower().split())
    cmd,_,arg=line.partition(' ')
    if line=='help':return HELP
    if cmd=='god' and arg in ('','on','off'):
        v.god_mode=(arg=='on') if arg else not v.god_mode
        if v.god_mode and v.road:v.road.damage=0.
        return 'Vehicle protection '+('on' if v.god_mode else 'off')
    if cmd=='money':
        if not (arg.isascii() and arg.isdecimal() and len(arg)<=7 and 1<=int(arg)<=1000000):
            return 'Use money 1 through money 1000000'
        v.wallet+=int(arg)
        v.career.save(v)
        return f'Wallet · ${v.wallet:,}'
    if line=='where':
        if not v.camera:return 'No position yet'
        x,z=v.camera[:2]
        if v.neighborhood:
            from pnw.street_map import coordinates
            lat,lon=coordinates(x,z)
            return f'{lat:.5f}, {lon:.5f} · {len(v.career.edits)} local edits'
        return f'{v.outing or "Ohanapecosh"} · x {x:.1f}  z {z:.1f} · {len(v.career.edits)} local edits'
    if cmd=='spawn':return spawn(v,arg)
    if line in ('repair','fuel'):
        if not v.road:return 'Enter a road vehicle first'
        if line=='repair':v.road.damage=0.
        else:v.road.fuel=1.
        v.career.save(v)
        return 'Vehicle repaired' if line=='repair' else 'Tank full'
    if cmd in ('time','season','weather'):
        if line=='weather auto':
            v.auto_weather=True
            v.weather=front(v.season,v.age)
            return 'Weather · Auto'
        attr,names={'time':('time_mode',TIMES),'season':('season',SEASONS),'weather':('weather',WEATHER)}[cmd]
        aliases={'cycle':'12-minute cycle','snow':'snow flurries','rain':'showers','fog':'dense fog'}
        for i,name in enumerate(names):
            if aliases.get(arg,arg)==name.lower():
                setattr(v,attr,i)
                if cmd=='weather':v.auto_weather=False
                return cmd.title()+' · '+name
        return 'Choose '+', '.join(names)
    if line=='home':
        if not v.camera or not (v.on_city_foot() or v.road):return 'Use home while walking or driving in town'
        if v.career.waypoint and v.career.waypoint[0]=='Your lot':
            v.career.waypoint=None
            return 'Lot marker off'
        west,east,south,north=v.movement_bounds()
        x,z=v.camera[:2]
        lots=(o for o in v.career.edits if o.kind=='lot' and west<o.x<east and south<o.z<north)
        lot=min(lots,key=lambda o:o.distance(x,z),default=None)
        if not lot:return 'No owned lot in this region'
        v.career.waypoint=('Your lot',lot.x,lot.z)
        return f'Nearest lot · {lot.distance(x,z):.0f} m · repeat home to clear'
    if line=='reset confirm':
        if v.career.waypoint and v.career.waypoint[0]=='Your lot':v.career.waypoint=None
        v.career.edits.clear()
        if hasattr(v.career,'fieldbook'):
            book=v.career.fieldbook
            book.end()
            book.crew=None
            book.sites.clear()
            book.key=book.tile=None
        v.career.household.walking=False
        v.career.household.order=-1
        v.career.edition+=1
        v.career.save(v)
        return 'Removed local lots, decor and damage · wallet and garage kept'
    if line in TABS['Build']+TABS['Decor'] and line!='reset':
        if not outside(v):return 'Stand outdoors on the regional map first'
        return edits.build(v,line)
    return 'Unknown command · select a preset or type help'


class Console:
    def __init__(self,menu):
        self.menu=menu
        self.tab=self.index=0
        self.text=''
        self.note=HELP
        self.confirm=False
        self.targets=[]

    def rows(self):
        return TABS[tuple(TABS)[self.tab]]

    def close(self):
        self.menu.console=None
        self.menu.view.resume_game()

    def cancel(self):
        self.confirm=False
        self.text=''
        self.note=HELP

    def run(self):
        v=self.menu.view
        line=self.text.strip().lower() or self.rows()[self.index]
        self.text=''
        if self.confirm:
            self.confirm=False
            line='reset confirm'
        elif line in ('reset','reset confirm'):
            self.note='Erase ALL profile lots, decorations and damage? Enter confirms · Esc cancels'
            self.confirm=True
            return
        self.note=execute(v,line)
        if v.career.warning:self.note+=' · '+v.career.warning

    def key(self,key):
        if key in ('`','~','escape','\x1b','pause'):
            if self.confirm:self.cancel()
            else:self.close()
        elif key in ('enter','\r'):self.run()
        elif self.confirm:return
        elif key in ('up','down','left','right','tab'):
            self.button(dict(up=11,down=12,left=13,right=14,tab=14)[key])
        elif key in ('backspace','\b','\x7f'):self.text=self.text[:-1]
        elif key=='space':self.text=(self.text+' ')[:48]
        elif len(key)==1 and key.isascii() and key.isprintable():self.text=(self.text+key)[:48]

    def button(self,b):
        if b in (1,6):self.key('escape')
        elif b==0:self.run()
        elif b in (11,12,13,14):
            self.cancel()
            if b in (13,14):
                self.tab=(self.tab+(1 if b==14 else -1))%len(TABS)
                self.index=0
            else:self.index=(self.index+(1 if b==12 else -1))%len(self.rows())

    def tap(self,x,y):
        for a,b,w,h,action,i in self.targets:
            if a<=x<a+w and b<=y<b+h:
                if action=='exit':self.key('escape')
                elif action=='submit':self.run()
                elif action=='tab':self.cancel();self.tab=i;self.index=0
                elif not self.confirm:self.index=i;self.text='';self.run()
                return

    def draw(self,ink,w,h):
        v=self.menu.view
        self.targets=[]
        columns=3 if w>=62 else 2
        rows=self.rows()
        count=math.ceil(len(rows)/columns)
        step=min(2.,(h-9)/count)
        base=4.6+count*step
        ink.fill((0,0,w,base+4.35),0x08181BF5)
        ink.fill((0,base+4.3,w,.14),0x53DAC2FF)
        ink.label(1,.4,'POCKET  /  SANDBOX',0x62EFCD)
        status=f'${v.wallet:,}  '+('GOD' if v.god_mode else '')
        ink.label(max(21,w-10-len(status)),.4,status,0xFFCF80)
        ink.label(w-7,.4,'Close',0xF1F5EA)
        self.targets.append((w-9,0,9,1.8,'exit',0))
        width=w/len(TABS)
        for i,name in enumerate(TABS):
            ink.fill((i*width,1.9,width-.3,1.95),0x28534FFF if i==self.tab else 0x142D32FF)
            ink.label(i*width+.8,2.35,name,0x76E1D9 if i==self.tab else 0xCDDCD7)
            self.targets.append((i*width,1.9,width,2,'tab',i))
        width=(w-2)/columns
        for i,label in enumerate(rows):
            x,y=1+i%columns*width,4.25+i//columns*step
            active=i==self.index and not self.text
            if active:ink.fill((x,y,width-.4,step-.1),0x386257FF)
            ink.label(x+.55,y+(step-1)/2,label[:int(width)-1],0xFFE1A4 if active else 0xC5D9D5)
            self.targets.append((x,y,width,step,'row',i))
        ink.label(1,base,self.note[:w-2],0xFFD181)
        if len(self.note)>w-2:ink.label(1,base+1,self.note[w-2:2*w-4],0xFFD181)
        ink.fill((.65,base+2.25,w-1.3,1.65),0x102930FF)
        prompt='reset confirm' if self.confirm else self.text or rows[self.index]
        ink.label(1.3,base+2.55,'> '+prompt[-max(1,w-17):]+'_',0xA6FDE4)
        ink.label(w-10,base+2.55,'Confirm' if self.confirm else 'Run',0xFFE1A4)
        self.targets.append((w-12,base+2,12,2,'submit',0))
