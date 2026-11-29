"""On-foot animation state. Headings use the game's +Z forward convention."""
import math


def limit(value,bound):
    return max(-bound,min(bound,value))


class FootGait:
    def __init__(self,yaw=0.):
        self.heading=yaw
        self.phase=self.speed=self.weight=self.run=self.look=0.
        self.stride=self.pitch=0.
        self.reverse=False
        self.toes=[yaw,yaw]

    def advance(self,dx,dz,yaw,dt,pitch=0.):
        if dt<=0:return
        dt=min(dt,.15)
        distance=math.hypot(dx,dz)
        gain=-math.expm1(-dt*11.)
        self.speed+=(min(7.,distance/dt)-self.speed)*gain
        target=yaw
        if distance>.0001:
            travel=math.atan2(dx,dz)
            angle=math.remainder(travel-yaw,math.tau)
            # Hysteresis keeps pure left/right input from alternating gait.
            if abs(angle)>1.9:self.reverse=True
            elif abs(angle)<1.55:self.reverse=False
            forward=travel+(math.pi if self.reverse else 0.)
            target=yaw+limit(math.remainder(forward-yaw,math.tau),.86)
        turn=math.remainder(target-self.heading,math.tau)
        if self.speed<.12:
            turn-=limit(turn,.48)
        rotation=limit(turn*(1.-math.exp(-dt*8.)),dt*3.8)
        self.heading=math.remainder(self.heading+rotation,math.tau)
        if distance>.0001:
            desired=math.remainder(forward-self.heading,math.tau)
            self.stride+=gain*math.remainder(desired-self.stride,math.tau)
        self.pitch+=gain*(limit(pitch*.52,.38)-self.pitch)
        self.look+=gain*(limit(math.remainder(yaw-self.heading,math.tau),.85)-self.look)
        self.run+=gain*(max(0.,min(1.,(self.speed-2.)/1.6))-self.run)
        # Turning on the spot takes short alternating steps.
        pivot=abs(rotation)*.23
        target_weight=min(1.,max(self.speed/.85,pivot/(dt*.65)))
        self.weight+=gain*(target_weight-self.weight)
        stride_length=.87*(1.10+1.05*self.run)*(1.-.3*abs(math.sin(self.stride)))
        cycles=(distance+pivot)/stride_length
        self.phase=(self.phase+(-12. if self.reverse else 12.)*cycles)%12.
        toe_target=self.heading+limit(self.stride,1.05)
        for i in range(2):
            phase=(self.phase/12.+i*.5)%1.
            # Keep the loaded foot's world heading through stance. Release it
            # near toe-off so the next landing is already aligned.
            swing=min(1.,max(0.,(phase-(.54-.16*self.run))/.14))
            angle=math.remainder(toe_target-self.toes[i],math.tau)
            self.toes[i]+=angle*(-math.expm1(-dt*(.8+19.*swing)))
            self.toes[i]=self.heading+limit(math.remainder(self.toes[i]-self.heading,math.tau),1.25)
