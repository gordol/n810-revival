"""Travel choices and the full prepared Rainier elevation grid."""
from pnw.weather import SEASONS,TIMES,weather_name,cycle_weather
from pnw.units import mph, feet
import math

from geometry import HeightField,Vec


def region_field():
    from rainier_data import download
    from terrain_elevation import grid
    download()
    meta,values=grid()
    nx,nz=meta['nx'],meta['nz']
    if nx*nz>257*257:raise ValueError('Regional walk supports the 257 by 257 Rainier export')
    lat=meta['latitude_first']+(nz-1)*meta['latitude_step']/2
    dx=6371000*math.radians(meta['longitude_step'])*math.cos(math.radians(lat))
    dz=6371000*math.radians(meta['latitude_step'])
    from pnw.summit_detail import attach
    field=HeightField(nx,nz,Vec(-(nx-1)*dx/2,0,-(nz-1)*dz/2),dx,dz,values,'meters')
    return attach(field,meta,approach=True)


def bounds(field):
    x,z=field.origin.x,field.origin.z
    return x,x+(field.nx-1)*field.dx,z,z+(field.nz-1)*field.dz


def summit_start(field):
    peak=max(range(len(field.values)),key=field.values.__getitem__)
    x=field.origin.x+(peak%field.nx)*field.dx
    z=field.origin.z+(peak//field.nx)*field.dz
    return x,max(field.origin.z,z-2200.)


class HikeMenu:
    def __init__(self,view):
        self.view=view
        self.trip=False
        self.selected_row=None

    def menu_lines(self,width):
        rows=list(self.lines(width))
        if self.selected_row is not None and self.selected_row<len(rows):
            rows[self.selected_row]='> '+rows[self.selected_row]
        return tuple(rows)

    def menu_button(self,button):
        if self.view.travel_job:return
        rows=self.lines(80)
        choices=[i for i,label in enumerate(rows) if label and label!=self.view.travel_error]
        choices=choices[1:]  # The first nonempty row is the page title.
        if getattr(self,'group',None)=='Credits':choices=[rows.index('Back')]
        if not choices:return
        if button in (11,12):
            step=1 if button==12 else -1
            if self.selected_row in choices:
                self.selected_row=choices[(choices.index(self.selected_row)+step)%len(choices)]
            else:self.selected_row=choices[0 if step==1 else -1]
        elif button in (0,14,1,13):
            if button in (1,13):
                target=next((i for i in choices if rows[i] in ('Back','Back to walk')),None)
                if target is None:
                    self.view.notebook=None
                    return
            else:target=self.selected_row if self.selected_row in choices else choices[0]
            if not self.activate_row(target):self.view.notebook=None
            if self.lines(80)!=rows:self.selected_row=None

    def activate_row(self,target):
        return self.tap_xy(0,target)

    def trip_spacing(self):
        return 2 if self.view.host.window(self.view.name).h>=23 else 1

    def lines(self,width):
        v=self.view
        if self.trip:
            rows=['Camp & sky','Season   '+SEASONS[v.season],
                  'Weather   '+weather_name(v)]
            if not v.regional:rows+=['Visit river overlook','Pack tent' if v.tent else 'Pitch tent at camp',
                                    'Bigfoot story   '+('On' if v.story else 'Off')]
            if not v.party:rows.append('Visit Mt Fremont lookout')
            rows.append('Light   '+TIMES[v.time_mode])
            if not v.regional:rows.append('Visit trout pool')
            rows.append('Back')
            if self.trip_spacing()==2:return tuple(line for row in rows for line in ('',row))
            return tuple(rows)
        if v.travel_job:return ('Opening terrain…','', 'Preparing the regional elevation map.')
        from rainier_data import installed
        switch='Return to Ohanapecosh' if v.regional else ('Open summit approach' if installed() else 'Download Rainier & hike')
        if v.party:switch='Leave family room to travel'
        outings=('Fish at trout pool','Gather camp supplies','Hot Springs Trail','Silver Falls Loop Trail')
        if v.regional:
            world=getattr(v,'world',None)
            detail=world and getattr(world[0],'inset',None)
            outings=('Put on skis','Climb summit ice','Hang glide','Paramotor') if detail else ()
            if detail and getattr(v,'meadow_site',None):outings+=('Mountain bike loop',)
        return ('Hike','','Pace   '+v.pace_name,'',switch,'','Back to walk','Paradise meadows' if not v.party else '','Camp & sky','Debug overlay   '+('On' if v.debug_overlay else 'Off'),*outings,v.travel_error[:width])

    def tap_xy(self,x,y):
        v=self.view
        if self.trip:
            y//=self.trip_spacing()
            if y==1:v.season=(v.season+1)%len(SEASONS)
            elif y==2:cycle_weather(v,1)
            elif not v.regional and y==3:v.move_to_view();return False
            elif not v.regional and y==4:
                v.tent=not v.tent
                if v.tent:v.move_to_view(camp=True);return False
                v.story=False
            elif not v.regional and y==5:
                v.story=not v.story
                if v.story:v.tent=True;v.move_to_view(camp=True);return False
            elif not v.party and y==(3 if v.regional else 6):
                if v.regional:v.visit_lookout();return False
                self.trip=False
                v.start_region(lookout_arrival=True)
            elif y==(3 if v.regional else 6)+int(not v.party):v.time_mode=(v.time_mode+1)%4
            elif not v.regional and y==7+int(not v.party):v.move_to_view(pool=True);return False
            elif y==(4 if v.regional else 8)+int(not v.party):self.trip=False
            return True
        if v.travel_job:return True
        if v.regional and y==10 and 'Put on skis' in self.lines(40):
            v.start_ski()
            return False
        if v.regional and y==11 and 'Climb summit ice' in self.lines(40):
            v.start_climb()
            return False
        if v.regional and y==12 and 'Hang glide' in self.lines(40):
            v.start_glide()
            return False
        if v.regional and y==13 and 'Paramotor' in self.lines(40):
            v.start_glide(powered=True)
            return False
        if v.regional and y==14 and 'Mountain bike loop' in self.lines(40):
            v.start_bike()
            return False
        if not v.regional and 10<=y<=13:
            if y==10:v.move_to_view(pool=True)
            elif y==11:v.gathering=True;v.move_to_view(camp=True)
            else:v.visit_trail(('Hot Springs Trail','Silver Falls Loop Trail')[y-12])
            return False
        if y==9:v.debug_overlay=not v.debug_overlay;return False
        if y==7 and not v.party:
            if v.regional:v.visit_meadow();return False
            v.start_region(meadow_arrival=True)
            return True
        if y==8:self.trip=True;return True
        if 1<=y<=2:
            v.pace_index=(v.pace_index+1)%len(v.paces)
        elif 3<=y<=4 and not v.party:
            if v.regional:
                v.return_to_valley()
                return False
            v.start_region()
        elif 5<=y<=7:return False
        return True


class ReliefMap:
    """North-up elevation overview. The terrain image itself is the touch target."""
    def __init__(self,view):
        self.view=view
        self.upload=True
        field=view.world[0]
        nx,nz=field.nx,field.nz
        self.rgb=bytearray()
        for j in reversed(range(nz)):
            for i in range(nx):
                k=j*nx+i
                y=field.values[k]
                slope=(field.values[j*nx+max(i-1,0)]-y)/field.dx
                shade=max(.55,min(1.25,.9+slope*.65))
                base=(63,98,75) if y<1500 else (147,142,103) if y<2600 else (222,226,225)
                self.rgb.extend(min(255,int(c*shade)) for c in base)
        self.rgb=bytes(self.rgb)

    def lines(self,width):return ()

    def frame(self,w,h):
        west,east,south,north=bounds(self.view.world[0])
        scale=min(w/(east-west),(h-48)/(north-south))
        rw=max(1,int((east-west)*scale));rh=max(1,int((north-south)*scale))
        return (w-rw)//2,20+(h-48-rh)//2,rw,rh

    def draw(self,ctx,rect):
        from pnw.river_overlay import Ink
        field=self.view.world[0]
        ink=Ink(ctx,rect)
        w,h=rect[2:]
        ink.fill((0,0,w/8,h/16),0x22352EFF)
        x,y,rw,rh=self.frame(w,h)
        self.draw_image(ctx,rect,x,y,rw,rh,field.nx,field.nz)
        west,east,south,north=bounds(field)
        if self.view.meadow_site:
            mx,mz=self.view.meadow_site
            sx=(x+(mx-west)/(east-west)*(rw-1))/8
            sy=(y+(north-mz)/(north-south)*(rh-1))/16
            ink.fill((sx-.25,sy-.125,.5,.25),0xFFABCAFF)
            ink.label(max(0,min(w//8-8,sx+1)),sy-.5,'Paradise',0xFFE0EC)
        px,pz=self.view.camera[:2]
        ink.fill(((x+(px-west)/(east-west)*(rw-1)-2)/8,(y+(north-pz)/(north-south)*(rh-1)-2)/16,.625,.3125),0xFFB52DFF)
        ink.label(0,0,'Tap terrain to start here'[:w//8],0xFFF4CF)
        ink.button((0,h/16-1.5,w//8,1.5),'Back')

    def draw_image(self,ctx,rect,x,y,rw,rh,nx,nz):
        import ctypes as C
        draw=ctx.lib.pocket_scene_river_map
        draw.argtypes=[C.c_void_p]+[C.c_int]*6+[C.c_void_p]
        ctx.check(draw(ctx.handle,rect[0]+x,rect[1]+y,rw,rh,nx,nz,self.rgb if self.upload else None))
        self.upload=False

    def tap_xy(self,x,y):
        window=self.view.host.window(self.view.name)
        w,h=(window.w-2)*8,(window.h-3)*16
        left,top,rw,rh=self.frame(w,h)
        px,py=(x+.5)*8,(y+.5)*16
        if py>=h-24:return False
        if left<=px<left+rw and top<=py<top+rh:
            west,east,south,north=bounds(self.view.world[0])
            self.view.map_position=(west+(east-west)*(px-left)/rw,north-(north-south)*(py-top)/rh)
            return False
        return True


class SummitClimb:
    """A fictional final pitch ending at the highest sample of the summit inset."""
    pitches=10
    stride=8.

    # Bearings from Columbia Crest to the central Sound and neighboring ranges.
    vistas=(('Puget Sound',47.31,-122.50),('Olympics',47.80,-123.71),
            ('Mount St Helens',46.19,-122.19),('Mount Hood',45.37,-121.70),
            ('Mount Adams',46.20,-121.49))

    dance_seconds=8.

    @property
    def dancing(self):
        return self.raised and self.wave<self.dance_seconds

    def next_vista(self):
        self.wave=max(self.wave,self.dance_seconds)
        self.vista=(self.vista+1)%len(self.vistas)

    @classmethod
    def approach(cls,start,end,height):
        obj=cls.__new__(cls)
        obj.x,obj.z=end
        obj.heading=math.atan2(end[0]-start[0],end[1]-start[1])
        obj.stride=math.dist(start,end)/cls.pitches
        obj.elevation=round(height(*end))
        obj.grips=obj.vista=0
        obj.distance=obj.wave=0.
        obj.raised=obj.panorama=False
        return obj

    def __init__(self,detail,panorama=False):
        self.panorama=panorama
        self.vista=0
        peak=max(range(len(detail.values)),key=detail.values.__getitem__)
        self.x=detail.origin.x+(peak%detail.nx)*detail.dx
        self.z=detail.origin.z+(peak//detail.nx)*detail.dz
        length=self.pitches*self.stride
        headings=[a*math.pi/4 for a in range(8)]
        self.elevation=round(detail.values[peak])
        self.heading=min(headings,key=lambda a:detail.height(
            self.x-length*math.sin(a),self.z-length*math.cos(a)))
        self.grips=0
        self.distance=0.
        self.raised=False
        self.wave=0.

    @property
    def arrived(self):
        return self.distance>=self.pitches*self.stride

    def reach(self):
        if self.raised and self.panorama:self.next_vista()
        elif self.arrived:self.raised=True
        elif self.distance>=self.grips*self.stride:self.grips+=1

    def advance(self,dt,height):
        self.distance=min(self.grips*self.stride,self.distance+dt*10.)
        remaining=self.pitches*self.stride-self.distance
        dx,dz=math.sin(self.heading),math.cos(self.heading)
        x,z=self.x-remaining*dx,self.z-remaining*dz
        if self.raised:
            self.wave+=dt
            if self.dancing:
                yaw=self.heading+math.pi
                tx,tz=x+4*math.sin(yaw),z+4*math.cos(yaw)
                return x,z,yaw,math.atan2(height(x,z)+1.25-height(tx,tz)-.40,4)
            if self.panorama:
                _,lat,lon=self.vistas[self.vista]
                yaw=math.atan2((lon+121.7603)*math.cos(math.radians(46.8523)),lat-46.8523)
                return x,z,yaw,.042
            return x,z,self.heading+math.pi,.08
        pitch=-math.atan2(height(x+dx*2,z+dz*2)-height(x,z),2.)
        return x,z,self.heading,pitch*.75

    def controls(self,w,h):
        buttons=[('exit_climb','Walk',(0,0,9,3))]
        if self.raised:
            buttons.append(('launch','Hang glide',(w-12,0,12,3)))
            if not self.dancing:buttons.append(('encore','Dance again',(0,h-5,min(13,w//2),5)))
            if self.panorama:buttons.append(('vista','Next view',(w-min(13,w//2),h-5,min(13,w//2),5)))
            return buttons
        if self.arrived:
            buttons.append(('reach','Raise flag',(w//2-7,h-6,14,5)))
        else:
            right=self.grips%2
            buttons.append(('reach','Grip >' if right else '< Grip',
                            (w-15 if right else 1,h//2,14,5)))
        return buttons

    def draw(self,ink,w,h):
        if not self.raised:
            # The planted pick stays high while the other hand swings forward.
            progress=1-(self.grips*self.stride-self.distance)/self.stride
            for side in (0,1):
                active=side==self.grips%2
                x=w*(.2 if side==0 else .8)
                y=h*(.72+.08*math.cos(math.pi*progress) if active else .78)
                lean=1 if side==0 else -1
                for j in range(10):
                    ink.fill((x+lean*j*.13,y+j*.43,.52,.52),0xD88642FF)
                ink.fill((x-1.5,y-.18,3.4,.4),0x617987FF)
                ink.fill((x+lean*1.4,y+.16,.42,.48),0x8CA7B5FF)
            label=f'{self.grips} / {self.pitches}'
            ink.label(w-len(label)-1,1,label,0xFFF6DA)
            return
        # Each pennant hangs from the same sagging cord. A gust travels along it.
        colors=(0xE77447FF,0x46A8A2FF,0xF1BF54FF,0xBB577BFF,0x668FD1FF)
        count=11
        width=w/count
        for i in range(count):
            for j in range(7):
                u=(i+j/7)/count
                y=h*.20+math.sin(math.pi*u)*1.8+(1-min(1.,self.wave))*2
                ink.fill((w*u,y,width/7+.03,.14),0x615444FF)
                if j in (0,6):continue
                length=(3-abs(j-3))*.54
                flutter=math.sin(self.wave*4-i*.63)*length*.15
                ink.fill((w*u+flutter,y+.12,width/7+.05,length),colors[i%len(colors)])
        title=f'Summit!  {self.elevation} m'
        ink.fill(((w-len(title))/2-1,2,len(title)+2,2),0x244B4CE8)
        ink.label((w-len(title))/2,2.5,title,0xFFF2CC)
        if self.panorama and not self.dancing:
            label=self.vistas[self.vista][0]
            ink.fill(((w-len(label))/2-1,4,len(label)+2,1.7),0x244B4CE8)
            ink.label((w-len(label))/2,4.2,label,0xFFF2CC)


class HangGlider:
    def __init__(self,climb,height,powered=False):
        self.powered=powered
        self.motor=powered
        self.fast=self.menu=False
        self.x,self.z=climb.x,climb.z
        self.altitude=height(self.x,self.z)+6.
        self.heading=climb.heading+math.pi
        self.stick=self.pitch_stick=self.bank=self.pitch=0.
        self.speed=22.
        self.drag=(0.,0.)
        self.contact=None
        self.keys=set()
        self.descending=self.landed=False
        self.clearance=6.

    def toggle_speed(self):
        self.fast=not self.fast

    def toggle_motor(self):
        self.motor=not self.motor
        self.descending=False

    def cancel_input(self):
        self.contact=None
        self.drag=(0.,0.)
        self.keys.clear()
        self.stick=self.pitch_stick=0.

    def advance(self,dt,height,limits):
        def axis(pad,drag,positive,negative):
            value=pad+drag+(positive in self.keys)-(negative in self.keys)
            return max(-1.,min(1.,value))
        roll=axis(self.stick,self.drag[0],'right','left')
        dive=axis(self.pitch_stick,self.drag[1],'up','down')
        blend=-math.expm1(-4*dt)
        self.bank+=(roll*abs(roll)**.45-self.bank)*blend
        self.pitch+=(dive-self.pitch)*blend
        self.heading+=self.bank*.95*dt
        cruise=46. if self.fast else 22.
        self.speed+=(cruise+12*self.pitch-self.speed)*(-math.expm1(-dt))
        west,east,south,north=limits
        x=self.x+self.speed*dt*math.sin(self.heading)
        z=self.z+self.speed*dt*math.cos(self.heading)
        self.x=max(west,min(east,x))
        self.z=max(south,min(north,z))
        if (x,z)!=(self.x,self.z) or self.descending:vertical=-12.
        elif self.motor:vertical=4.
        else:vertical=-2.3
        self.altitude+=dt*(vertical-10*max(0.,self.pitch)-1.5*min(0.,self.pitch))
        ground=height(self.x,self.z)
        self.clearance=max(0.,self.altitude-ground)
        if not self.clearance:self.landed=True
        return self.x,self.z,self.heading,.14+.08*self.descending+.4*self.pitch

    def wheel_items(self):
        items=[('descend','Glide' if self.descending else 'Descend',0.),
                ('wheel','Close',math.pi/2),
                ('fast','Cruise' if self.fast else 'Fast',-math.pi/2)]
        if self.powered:items.append(('motor','Power off' if self.motor else 'Power on',math.pi))
        return items

    def radius(self,w,h):
        return min(122.,w*3.8,h*7.4)

    def controls(self,w,h):
        if not self.menu:return [('wheel','Flight',(w-11,0,11,3))]
        buttons=[]
        for action,label,angle in self.wheel_items():
            r=self.radius(w,h)*.65
            x=w/2+r*math.cos(angle)/8
            y=h/2+r*math.sin(angle)/16
            buttons.append((action,label,(x-5,y-1,10,2)))
        return buttons

    def wheel_choice(self,x,y,w,h):
        dx,dy=(x-w/2)*8,(y-h/2)*16
        if not self.radius(w,h)*.26<=math.hypot(dx,dy)<=self.radius(w,h):return None
        angle=math.atan2(dy,dx)
        for action,_,center in self.wheel_items():
            if abs(math.remainder(angle-center,math.tau))<=math.pi/4:return action
        return None

    def draw(self,ink,w,h):
        ink.fill((.5,.6,13,3.6),0x203837DC)
        ink.label(1,1,f'{mph(math.hypot(self.speed,getattr(self,"side_speed",0.)))}',0xFFF4DC)
        ink.label(1,2,f'{feet(self.clearance)} AGL',0xFFF4DC)
        ink.label(1,3,f'{round(self.altitude)} m ASL',0xFFF4DC)
        if self.menu:
            for _,_,angle in self.wheel_items():
                ink.sector(w/2,h/2,self.radius(w,h),angle)


def rider_bank(speed, turn_rate, limit=math.radians(15)):
    angle=.42*math.atan(speed*turn_rate/9.81)
    return max(-limit,min(limit,angle))


def pedal_phase(phase,speed,dt):
    return (phase+dt*min(1.5,max(0.,speed)/4.5))%1.


def pedal_sway(previous,phase,speed,effort,dt):
    # A seated rider rocks slightly across the crank during each downstroke.
    amplitude=math.radians(1.4)*min(1.,max(0.,speed)/1.5)*max(0.,min(1.,effort))
    target=amplitude*math.sin(math.tau*phase)
    return previous+(target-previous)*(-math.expm1(-dt*12.))


class BikeLoop:
    """Assisted family circuit on the regional terrain."""
    def __init__(self,center):
        self.center=center
        self.angle=self.speed=self.bank=self.fork=self.pedal_phase=self.pedal_sway=0.
        self.pedaling=True

    def position(self,a):
        x,z=self.center
        return x+70*math.sin(a),z+45*math.sin(2*a)

    def build_track(self,height,face):
        previous=None
        for i in range(361):
            a=i*math.tau/360
            x,z=self.position(a)
            yaw=math.atan2(70*math.cos(a),90*math.cos(2*a))
            edge=[]
            for width in (-1.3,1.3):
                px,pz=x+width*math.cos(yaw),z-width*math.sin(yaw)
                edge.append(Vec(px,height(px,pz)+.04,pz))
            if previous:
                face(previous[0],edge[0],previous[1],(151,139,116),.53)
                face(edge[0],edge[1],previous[1],(151,139,116),.53)
            previous=edge

    def advance(self,dt,height):
        x,z=self.position(self.angle)
        tx,tz=self.position(self.angle+.01)
        if dt==0:
            return x,z,math.atan2(tx-x,tz-z),.10
        heading=math.atan2(tx-x,tz-z)
        segment=math.hypot(tx-x,tz-z)
        grade=(height(tx,tz)-height(x,z))/segment
        target=max(2.,min(11.,6.-8.*grade)) if self.pedaling else 0.
        self.speed+=(target-self.speed)*(-math.expm1(-dt*(1.4 if self.pedaling else 5.)))
        if not self.pedaling and self.speed<.05:self.speed=0.
        self.angle=(self.angle+.01*dt*self.speed/segment)%math.tau
        x,z=self.position(self.angle)
        tx,tz=self.position(self.angle+.01)
        yaw=math.atan2(tx-x,tz-z)
        rate=math.remainder(yaw-heading,math.tau)/dt
        if self.pedaling:self.pedal_phase=pedal_phase(self.pedal_phase,self.speed,dt)
        self.pedal_sway=pedal_sway(self.pedal_sway,self.pedal_phase,self.speed,self.pedaling,dt)
        self.bank+=(rider_bank(self.speed,rate)-self.bank)*(-math.expm1(-dt*5))
        self.fork=math.atan(1.1*rate/self.speed) if self.speed>.1 else 0.
        return x,z,yaw,.10


class TrailBike(BikeLoop):
    """Assisted steering along a surveyed trail. The rider pedals or brakes."""
    def __init__(self,points):
        from itertools import accumulate
        super().__init__(points[0])
        self.points=points
        self.stations=tuple(accumulate(map(math.dist,points,points[1:]),initial=0.))
        self.heading=self.bearing(0.)

    def position(self,a):
        from bisect import bisect_right
        if a>=self.stations[-1]:return self.points[-1]
        i=bisect_right(self.stations,a)-1
        t=(a-self.stations[i])/(self.stations[i+1]-self.stations[i])
        return tuple(p+(q-p)*t for p,q in zip(self.points[i],self.points[i+1]))

    def bearing(self,s):
        x,z=self.position(max(0.,s-1))
        u,w=self.position(s+1)
        return math.atan2(u-x,w-z)

    def advance(self,dt,height):
        s=self.angle  # distance on this open track, rather than loop angle
        x,z=self.position(s)
        remaining=self.stations[-1]-s
        if dt<=0 or remaining<=0:return x,z,self.heading,.1
        u,w=self.position(s+2)
        grade=(height(u,w)-height(x,z))/min(2.,remaining)
        # Power-limited pedal force, gravity along the grade and aero drag.
        pull=min(2.8,3.6/max(1.,self.speed)) if self.pedaling else -6.
        accel=pull-9.81*grade/math.hypot(1.,grade)-.14-.007*self.speed**2
        if not self.pedaling:accel=min(-2.,accel)
        # Look through bends. Respect available lateral grip and brake for
        # the end of the track instead of wrapping back to the trailhead.
        limit=math.sqrt(8*remaining)
        for d in (2,5,10,20,40):
            if d>=remaining:break
            bend=abs(math.remainder(self.bearing(s+d)-self.heading,math.tau))
            if bend>.04:limit=min(limit,math.sqrt(3.5*d/bend+6*max(0,d-6)))
        if self.speed>limit:accel=min(accel,-4.)
        self.speed=min(18.,max(0.,self.speed+accel*dt))
        self.angle=min(self.stations[-1],s+dt*self.speed)
        if self.angle>=self.stations[-1]:
            self.pedaling=False
            self.speed=0.
        yaw=self.bearing(self.angle)
        rate=math.remainder(yaw-self.heading,math.tau)/dt
        self.heading=yaw
        self.fork=math.atan(1.1*rate/self.speed) if self.speed>.1 else 0.
        self.bank+=(rider_bank(self.speed,rate,.62)-self.bank)*(-math.expm1(-dt*5))
        if self.pedaling:self.pedal_phase=pedal_phase(self.pedal_phase,self.speed,dt)
        self.pedal_sway=pedal_sway(self.pedal_sway,self.pedal_phase,self.speed,self.pedaling,dt)
        return *self.position(self.angle),yaw,.1-.5*math.atan(grade)
