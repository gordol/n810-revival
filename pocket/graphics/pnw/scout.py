"""Local remote camera. World streaming and interaction stay at the pilot."""
import math


class Scout:
    radius=65.

    def __init__(self,view):
        self.home=view.camera[:2]
        self.x,self.z=self.home
        self.yaw=view.camera[2]
        self.pitch=.83
        self.height=12.
        self.y=view.walk_height(*self.home)+self.height
        self.contacts={}
        self.keys=set()

    def tools(self,width,height):
        return [(action,label,(width-12,row,12,3)) for action,label,row in
                (('pause','Pause',0),('rise','Up +4',4),('drop','Down -4',7),('recall','Recall',height-4))]

    def touch(self,view,slot,x,y,width,height,button,released):
        if released:
            self.contacts.pop(slot,None)
        elif slot in self.contacts:
            anchor=self.contacts[slot][:3]
            self.contacts[slot]=(*anchor,x,y)
        elif not button and 0<=x<width and 0<=y<height:
            for action,_,(a,b,w,h) in self.tools(width,height):
                if a<=x<a+w and b<=y<b+h:
                    self.action(view,action)
                    break
            else:self.contacts[slot]=(x<width/2,x,y,x,y)
        else:return False
        return True

    def action(self,view,action):
        if action=='recall':
            view.scout=None
            view.career.active.discard('Scout drone')
            view.pixel_dirty=True
        elif action=='pause':view.pause_game()
        elif action in ('rise','drop'):
            self.height=max(2.,min(45.,self.height+(4 if action=='rise' else -4)))

    def key(self,view,key,pressed):
        if not pressed:self.keys.discard(key)
        elif key=='r':self.action(view,'recall')
        else:self.keys.add(key)
        return True

    def advance(self,view,dt):
        dt=max(0.,min(.12,dt))
        side,back,turn,look=view.pad_sticks
        for move,a,b,x,y in self.contacts.values():
            if move:side,back=(x-a)/8,(y-b)/4
            else:turn,look=(x-a)/8,(y-b)/4
        def axis(value,positive,negative):
            return max(-1.,min(1.,value+(positive in self.keys)-(negative in self.keys)))
        side=axis(side,'d','a')
        forward=axis(-back,'w','s')
        self.yaw+=axis(turn,'right','left')*dt*1.9
        self.pitch=max(-.45,min(1.52,self.pitch+axis(look,'down','up')*dt*1.4))
        self.height=max(2.,min(45.,self.height+axis(0.,'e','q')*dt*10))
        west,east,south,north=view.movement_bounds()
        walls=[w for w in (view.street_walls,view.nearby_walls) if w]
        steps=max(1,math.ceil(12*dt/.3))
        stride=12*dt/steps/max(1.,math.hypot(side,forward))
        sin,cos=math.sin(self.yaw),math.cos(self.yaw)
        for _ in range(steps):
            x=max(west,min(east,self.x+stride*(sin*forward+cos*side)))
            z=max(south,min(north,self.z+stride*(cos*forward-sin*side)))
            distance=math.dist(self.home,(x,z))
            if distance>self.radius:
                a,b=self.home
                x,z=a+(x-a)*self.radius/distance,b+(z-b)*self.radius/distance
            ground=view.terrain_height(x,z)
            # Block lateral travel into buildings. Limit descent above roofs.
            if ground>self.y-.5 or any(w.contact(x,z,self.y,.35) for w in walls):
                x,z=self.x,self.z
                ground=view.terrain_height(x,z)
            floor=ground+.5
            for w in walls:floor=max(floor,w.roof_height(x,z,self.y)+.5)
            limit=dt*12/steps
            self.y=max(floor,self.y+max(-limit,min(limit,ground+self.height-self.y)))
            self.x,self.z=x,z

    def scanning(self,view,target,walls):
        dx,dz=target[0]-self.x,target[1]-self.z
        dy=self.y-view.walk_height(*target)-2.4
        distance=math.hypot(dx,dy,dz)
        # Match the crosshair to the marker, including camera tilt.
        forward=dx*math.sin(self.yaw)+dz*math.cos(self.yaw)
        if distance>24 or forward*math.cos(self.pitch)+dy*math.sin(self.pitch)<.985*distance:return False
        steps=math.ceil(distance/.75)
        for i in range(1,steps):
            t=i/steps
            x,y,z=self.x+t*dx,self.y-t*dy,self.z+t*dz
            if y<view.terrain_height(x,z) or any(w.contact(x,z,y,.4) for w in walls):return False
        return True

    def status(self,view):
        dx,dz=self.home[0]-self.x,self.home[1]-self.z
        distance=math.hypot(dx,dz)
        angle=math.remainder(math.atan2(dx,dz)-self.yaw,math.tau)
        direction='' if distance<1 else ' ahead' if abs(angle)<.2 else ' right' if angle>0 else ' left'
        return f'SCOUT   {self.y-view.terrain_height(self.x,self.z):.0f}m AGL   Home {distance:.0f}m{direction}'
