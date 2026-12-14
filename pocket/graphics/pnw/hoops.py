"""Basketball in the walking scene. Coordinates are metres from the rim."""
import math

from pnw import neighbors
from pnw.world_edits import Edit

RIM=1.58
YARD_RIM=2.30
RADIUS=.084
RING=.21
STEP=1/120
REBOUND=1.08
PASS=.55


def yard(v,site):
    """Find a level strip parallel to the facade, clear of the stoop and road."""
    from pnw.seattle_places import nearby_driving_segments
    lanes=nearby_driving_segments(math.floor(site.x/32),math.floor(site.z/32),1,False,v.neighborhood.scenery_path)
    props=[p for p in (site.post,site.bins,site.bed) if p]
    walls=[w for w in v.wall_layers if w]

    def clear(x,z,floor):
        h=v.walk_height(x,z)
        if abs(h-floor)>.14 or any(w.contact(x,z,h+.7,.55) for w in walls):return False
        if any(math.hypot(x-a,z-b)<1.05 for a,b in props):return False
        if any(math.hypot(x-car.x,z-car.z)<3. for car in v.parked_cars):return False
        for a,b,dx,dz,l2,w in lanes:
            t=max(0.,min(1.,((x-a)*dx+(z-b)*dz)/l2))
            if math.hypot(x-a-t*dx,z-b-t*dz)<w+.85:return False
        return True

    for offset in (4.,5.,6.,7.,8.):
        for side in (0.,-2.,2.):
            rim=site.point(side+1.35,-offset)
            floor=v.walk_height(*rim)
            # Include the back of the stand and both ends of the shooting lane.
            if all(clear(*site.point(side+i*.65,-offset+j*.65),floor)
                   for i in range(-4,5) for j in range(-2,3)):
                return *rim,floor


def invite(v,site,host):
    court=yard(v,site)
    if not court:return 'No level space outside for a hoop here'
    v.hoops=g=Hoops(v,site,host,court)
    v.apartment=(None,0)
    # Use the normal arrival path, including cancelling held movement.
    v.trip_pose=(*g.point(.55,-3.5),g.yaw+math.atan2(-.55,3.5),-.184)


class Hoops:
    def __init__(self,v,site,host=None,court=None):
        self.site=site
        self.host=host
        self.cabinet=isinstance(site,Edit)
        if host:
            self.x,self.z,self.floor=court
            self.yaw=math.atan2(-site.nz,site.nx)
            self.name=neighbors.resident(host).name
            self.partner=(-1.10,-2.85)
            # Match the raised grip on the two NPC meshes and the height
            # variation in market_people. Reach is local to the thrower.
            seed=neighbors.actor_key(host)
            scale=.87+.016*((seed>>7)&15)
            reach,height=(.55,1.29) if seed&1 else (.61,1.39)
            self.grip=reach*scale,height*scale,0.
        else:
            self.floor=v.terrain_height(site.x,site.z) if self.cabinet else v.walk_height(*v.camera[:2])
            depth=-.94 if self.cabinet else 3.51
            self.x,self.z=site.point(0.,depth)
            self.yaw=site.yaw if self.cabinet else math.atan2(-site.nx,-site.nz)
        self.radius=.118 if host else RADIUS
        self.hold=(.52,1.19,.214) if host else (.37,1.13,0.)
        self.rim=YARD_RIM if host else RIM
        self.s,self.c=math.sin(self.yaw),math.cos(self.yaw)
        self.stand=0.
        if host:
            self.partner_floor=v.walk_height(*self.point(*self.partner))
            self.stand=self.floor+self.rim-v.walk_height(*self.point(0.,.81))
        self.turn=self.round=0
        self.scores=[0,0]
        self.ball=None
        self.wait=self.flex=0.
        self.hint(v,'Face the hoop · E to shoot · turn away + E to finish')

    def point(self,u,d):
        return self.x+self.c*u+self.s*d,self.z+self.c*d-self.s*u

    def hint(self,v,text):
        self.note=v.photo_hint=text
        v.hint_until=v.age+6
        v.pixel_dirty=True

    def active(self,v):
        if not v.on_city_foot() or not v.neighborhood or v.upper_room or v.travel_job or v.scout:return False
        if self.host:
            return (not v.visiting() and math.hypot(v.camera[0]-self.x,v.camera[1]-self.z)<6.
                    and self.site.local(*v.camera[:2])[1]<0 and neighbors.home_now(v,self.host))
        if self.cabinet:
            return (self.site in v.career.edits and self.site.distance(*v.camera[:2])<5
                    and not v.visiting() and not (v.neighborhood.room and v.neighborhood.room.contains(*v.camera[:2])))
        return v.neighborhood.room==self.site and self.site.contains(*v.camera[:2])

    def player(self,v):
        x,z,yaw=v.camera[:3]
        dx,dz=x-self.x,z-self.z
        return dx*self.c-dz*self.s,dx*self.s+dz*self.c,yaw-self.yaw

    def action(self,v):
        u,d,a=self.player(v)
        if not self.active(v) or u*math.sin(a)+d*math.cos(a)>=0:
            v.hoops=None
            self.hint(v,'Finished shooting hoops')
        elif self.ball or self.turn:return
        elif d>-.85:
            self.hint(v,'Step back from the hoop')
        elif math.hypot(u,d)>5:
            self.hint(v,'Move within 5 m of the hoop')
        elif abs(u*math.cos(a)-d*math.sin(a))>.86:
            self.hint(v,'Line up with the rim')
        else:
            self.shoot(u,d,a,v.walk_height(*v.camera[:2])-self.floor if self.host else 0.)
            self.hint(v,f'Shot {self.round+1} of 3' if self.host else 'Shooting hoops')

    def shoot(self,u,d,a,rise):
        # Assist range only. Horizontal aim comes from the actual heading.
        reach=math.hypot(u,d)
        t=min(.98,.76+.04*reach) if self.host else min(.79,.60+.04*reach)
        s,c=math.sin(a),math.cos(a)
        arm,h,side=self.grip if self.turn else self.hold
        h+=rise
        self.ball=(u+arm*s+side*c,h,d+arm*c-side*s)
        speed=(reach-arm)/t
        # Bring the lateral hand offset back to the sight line at the rim.
        self.velocity=(s*speed-side*c/t,(self.rim-h)/t+4.905*t,c*speed+side*s/t)
        self.spin=self.flight=0.
        self.made=False

    def step(self,dt):
        u,h,d=self.ball
        x,y,z=self.velocity
        old=h
        u+=x*dt
        h+=(y-4.905*dt)*dt
        d+=z*dt
        y-=9.81*dt
        # Only the face of the board can bank a shot.
        if (d-z*dt<=.27-self.radius<d and abs(u)<.59+self.radius
                and -.105-self.radius<h-self.rim<.575+self.radius):
            d=.27-self.radius
            z*=-.58
        r=math.hypot(u,d)
        gap=math.hypot(r-RING,h-self.rim)
        if 0<gap<self.radius+.016 and r>0:
            nx,ny,nz=u/r*(r-RING)/gap,(h-self.rim)/gap,d/r*(r-RING)/gap
            normal=nx*x+ny*y+nz*z
            if normal<0:
                x-=1.57*normal*nx
                y-=1.57*normal*ny
                z-=1.57*normal*nz
        if not self.made and old>=self.rim>h and r<RING-self.radius:
            self.scores[self.turn]+=1
            self.made=True
            self.flex=.3
            x*=.13
            z*=.13
        # Counter in a shop or the cabinet return tray.
        base=1.05 if not self.host and d>-.18 and abs(u)<.78 else .025
        if h<base+self.radius and y<0:
            h=base+self.radius
            x,y,z=x*.63,-y*.48,min(-.68,z*.65)
        self.ball=u,h,d
        self.velocity=x,y,z
        self.spin+=dt*410
        self.flight+=dt

    def update(self,v,dt):
        if not self.active(v):
            v.hoops=None
            if v.photo_hint==self.note:v.hint_until=v.age
            return
        self.flex=max(0.,self.flex-dt)
        if not self.ball:
            if self.turn:
                self.wait-=dt
                if self.wait<=0:
                    u,d=self.partner
                    error=math.sin(int(self.host[-4:],16)+self.round*2.4)*.135
                    self.shoot(u,d,math.atan2(-u,-d)+error,self.partner_floor-self.floor)
            return
        # Gather the rebound into a short return pass. Follow the recipient
        # as they move, keeping the ball in view while turns change.
        while dt>0 and self.flight<REBOUND:
            step=min(STEP,dt,REBOUND-self.flight)
            self.step(step)
            dt-=step
        if self.flight<REBOUND:return
        self.flight+=dt
        if self.flight<REBOUND+PASS:return
        self.ball=None
        note='Basket' if self.made else 'Miss'
        if not self.host:
            self.round+=1
            self.hint(v,f'{note} · {self.scores[0]} of {self.round} · E to shoot')
            return
        score=f'You {self.scores[0]} · {self.name} {self.scores[1]}'
        if not self.turn:
            self.wait=.8
            self.turn=1
            self.hint(v,f'{note} · {score} · {self.name} to shoot')
        else:
            self.turn=0
            self.round+=1
            if self.round==3:
                neighbors.bond(v,self.host)
                v.hoops=None
                self.hint(v,score+' · Friendship +1')
            else:self.hint(v,score+' · E to shoot')

    def actors(self,v):
        yaw=math.degrees(self.yaw)
        yield 74,self.x,self.floor+self.rim,self.z,yaw,self.flex/.3,self.stand
        if self.ball and self.flight<REBOUND:
            u,h,d=self.ball
            spin=self.spin
        else:
            passing=bool(self.ball)
            if self.host and bool(self.turn)!=passing:
                u,d=self.partner
                a=math.atan2(-u,-d)
                arm,h,side=self.grip
                h+=self.partner_floor-self.floor
            else:
                u,d,a=self.player(v)
                arm,h,side=self.hold
                if self.host:h+=v.walk_height(*v.camera[:2])-self.floor
            u+=arm*math.sin(a)+side*math.cos(a)
            d+=arm*math.cos(a)-side*math.sin(a)
            spin=0.
            if passing:
                t=(self.flight-REBOUND)/PASS
                x,y,z=self.ball
                u,h,d=x+(u-x)*t,y+(h-y)*t+1.4*t*(1-t),z+(d-z)*t
                spin=self.spin
        x,z=self.point(u,d)
        yield 75,x,self.floor+h,z,yaw,spin,self.radius

    def partner_pose(self,v):
        u,d=self.partner
        x,z=self.point(u,d)
        yaw=math.degrees(self.yaw+math.atan2(-u,-d))
        if self.turn:reach=max(0.,1-self.flight/PASS) if self.ball else 1.
        elif self.ball:reach=max(0.,(self.flight-REBOUND)/PASS)
        else:reach=0.
        pose=14.+reach*reach*(3-2*reach)
        key=neighbors.actor_key(self.host)
        v.street.activity[key]=('home',0,self.host)
        return 0,x,self.partner_floor,z,yaw,pose,key
