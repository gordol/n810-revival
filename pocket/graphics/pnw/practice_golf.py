"""Three short practice holes. Ball flight and rolling share the walking world."""
import math

class Round:
    def __init__(self,origin):
        self.origin=origin
        self.hole=self.strokes=self.total=0
        self.club=0
        self.charge=self.flight=None
        self.ball=origin
        self.finished=False

    @property
    def flag(self):
        dx,dz=((0,30),(22,16),(-12,-4))[min(2,self.hole)]
        return self.origin[0]+dx,self.origin[1]+dz

    def power(self,now):
        return 1-abs((now-self.charge)%2-1)

    def swing(self,now,yaw):
        if self.finished or self.flight:return
        if self.charge is None:
            self.charge=now
            return
        distance=(3+42*self.power(now)) if self.club==0 else (.25+8*self.power(now))
        self.charge=None
        self.strokes+=1
        self.total+=1
        self.flight=(now,self.ball,distance,yaw)

    def position(self,now):
        if self.flight is None:return *self.ball,0.
        start,(x,z),distance,yaw=self.flight
        t=max(0.,min(1.,(now-start)/(1.4 if self.club==0 else 1.)))
        travel=distance*t*(2-t)
        point=(x+travel*math.sin(yaw),z+travel*math.cos(yaw))
        lift=distance*.7*t*(1-t) if self.club==0 else 0.
        if t==1.:
            self.ball=point
            self.flight=None
            if math.dist(point,self.flag)<.9:
                self.ball=self.flag
                self.hole+=1
                self.finished=self.hole==3
                self.strokes=0
        return *point,lift
