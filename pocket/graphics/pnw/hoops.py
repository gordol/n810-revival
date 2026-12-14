"""Soft basketball in the walking scene. Coordinates are metres from the rim."""
import math

from pnw import neighbors
from pnw.home_interior import STOREY
from pnw.world_edits import Edit

RIM=1.58
RADIUS=.084
RING=.21
STEP=1/120
REBOUND=1.08
PASS=.55


class Hoops:
    def __init__(self,v,site,host=None):
        self.site=site
        self.host=host
        self.cabinet=isinstance(site,Edit)
        if host:
            self.level=neighbors.unit(v,site)
            self.floor=site.main+self.level*STOREY
            self.name=neighbors.resident(host).name
            # Clear the framed picture, desk and bookcase, even in a narrow flat.
            depth=site.depth-.41
            self.partner=(-2.94,max(site.end+.45-depth,-1.48))
            # Match the raised grip on the two NPC meshes and the height
            # variation in market_people. Reach is local to the thrower.
            seed=neighbors.actor_key(host)
            scale=.87+.016*((seed>>7)&15)
            reach,height=(.55,1.29) if seed&1 else (.61,1.39)
            self.grip=reach*scale,height*scale
        else:
            self.floor=v.terrain_height(site.x,site.z) if self.cabinet else v.walk_height(*v.camera[:2])
            depth=-.94 if self.cabinet else 3.51
        self.x,self.z=site.point(1.62 if host else 0.,depth)
        self.yaw=site.yaw if self.cabinet else math.atan2(-site.nx,-site.nz)
        self.s,self.c=math.sin(self.yaw),math.cos(self.yaw)
        self.turn=self.round=0
        self.scores=[0,0]
        self.ball=None
        self.wait=self.flex=0.
        self.hint(v,'Face the hoop · E to shoot · turn away + E to finish')

    def hint(self,v,text):
        self.note=v.photo_hint=text
        v.hint_until=v.age+6
        v.pixel_dirty=True

    def active(self,v):
        if not v.on_city_foot() or not v.neighborhood or v.upper_room or v.travel_job or v.scout:return False
        if self.host:
            e=v.visiting()
            return (e==self.site and neighbors.unit(v,e)==self.level
                    and e.local(*v.camera[:2])[1]>=e.end and neighbors.home_now(v,self.host))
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
            self.shoot(u,d,a)
            self.hint(v,f'Shot {self.round+1} of 3' if self.host else 'Shooting hoops')

    def shoot(self,u,d,a):
        # Assist range only. Horizontal aim comes from the actual heading.
        # A low arc leaves clearance under the living room ceiling.
        reach=math.hypot(u,d)
        t=min(.79,.60+.04*reach)
        s,c=math.sin(a),math.cos(a)
        arm,h=self.grip if self.turn else (.37,1.30)
        self.ball=(u+arm*s,h,d+arm*c)
        speed=(reach-arm)/t
        self.velocity=(s*speed,(RIM-h)/t+4.905*t,c*speed)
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
        # The foam ball can bank off the board or glance off the rim.
        if d>.27-RADIUS and z>0:
            d=.27-RADIUS
            z*=-.58
        if self.host:
            if h>2.37-RADIUS and y>0:
                h=2.37-RADIUS
                y*=-.48
            # Bounce off the side of the bookcase, next to the hoop.
            edge=self.site.width-1.62-1.-RADIUS
            if u>edge and d>-.18 and x>0:
                u=edge
                x*=-.55
        r=math.hypot(u,d)
        gap=math.hypot(r-RING,h-RIM)
        if 0<gap<RADIUS+.016 and r>0:
            nx,ny,nz=u/r*(r-RING)/gap,(h-RIM)/gap,d/r*(r-RING)/gap
            normal=nx*x+ny*y+nz*z
            if normal<0:
                x-=1.57*normal*nx
                y-=1.57*normal*ny
                z-=1.57*normal*nz
        if not self.made and old>=RIM>h and r<RING-RADIUS:
            self.scores[self.turn]+=1
            self.made=True
            self.flex=.3
            x*=.13
            z*=.13
        # Counter in a shop or the cabinet return tray.
        base=1.05 if not self.host and d>-.18 and abs(u)<.78 else .025
        if h<base+RADIUS and y<0:
            h=base+RADIUS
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
                    self.shoot(u,d,math.atan2(-u,-d)+error)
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
        yield 74,self.x,self.floor+RIM,self.z,yaw,self.flex/.3,0
        if self.ball and self.flight<REBOUND:
            u,h,d=self.ball
            spin=self.spin
        else:
            passing=bool(self.ball)
            if self.host and bool(self.turn)!=passing:
                u,d=self.partner
                a=math.atan2(-u,-d)
                arm,h=self.grip
            else:
                u,d,a=self.player(v)
                arm,h=.37,1.13
            u+=arm*math.sin(a)
            d+=arm*math.cos(a)
            spin=0.
            if passing:
                t=(self.flight-REBOUND)/PASS
                x,y,z=self.ball
                u,h,d=x+(u-x)*t,y+(h-y)*t+1.4*t*(1-t),z+(d-z)*t
                spin=self.spin
        yield 75,self.x+self.c*u+self.s*d,self.floor+h,self.z+self.c*d-self.s*u,yaw,spin,0

    def partner_pose(self,person):
        u,d=self.partner
        x,z=self.x+self.c*u+self.s*d,self.z+self.c*d-self.s*u
        yaw=math.degrees(self.yaw+math.atan2(-u,-d))
        if self.turn:reach=max(0.,1-self.flight/PASS) if self.ball else 1.
        elif self.ball:reach=max(0.,(self.flight-REBOUND)/PASS)
        else:reach=0.
        pose=14.+reach*reach*(3-2*reach)
        return 0,x,self.floor,z,yaw,pose,person[6]
