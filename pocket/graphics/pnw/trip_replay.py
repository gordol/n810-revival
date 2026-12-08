"""Sample a planned road trip on its driving-time clock."""
from bisect import bisect_right
import json
import math


class TripReplay:
    rates = (.5,1.,2.,4.,12.)

    def __init__(self,path,rate):
        trip = json.loads(path.read_text())
        self.name = trip['destination']
        self.times = []
        points = []
        for t,x,z in trip['points']:
            if not all(math.isfinite(v) for v in (t,x,z)) or (self.times and t<self.times[-1]):
                raise ValueError('Invalid road trip geometry or timing')
            if self.times and t==self.times[-1]:
                points[-1]=(x,z)
            else:
                points.append((x,z))
                self.times.append(t)
        if len(points)<2 or self.times[0]!=0:
            raise ValueError('Road trip needs a timed route starting at zero')
        self.route = tuple(points)
        self.rate = rate
        self.elapsed = 0.

    def advance(self,seconds):
        self.elapsed = min(self.times[-1],self.elapsed+seconds*self.rate)
        i = min(len(self.times)-2,bisect_right(self.times,self.elapsed)-1)
        x,z = self.route[i]
        u,v = self.route[i+1]
        duration = self.times[i+1]-self.times[i]
        fraction = (self.elapsed-self.times[i])/duration
        speed = math.hypot(u-x,v-z)/duration if self.elapsed<self.times[-1] else 0.
        return x+(u-x)*fraction,z+(v-z)*fraction,math.atan2(u-x,v-z),speed
