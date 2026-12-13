"""An isolated Pocket window host in the pause view, with local game shortcuts."""
from functools import lru_cache
import time

from core import Host,Window
from widgets import Clock,CalendarView


@lru_cache(maxsize=4)
def desktop(width,height,title,lines):
    # Only compose the inner desktop when its content changes.
    inner=Host(width,height,[Window(title,0,0,width,height,lines=lines)])
    return tuple(''.join(inner.cell(x,y).char for x in range(width)) for y in range(height))


class Handset:
    def __init__(self,menu):
        self.menu=menu
        self.clock=Clock()
        self.calendar=None
        self.depth=0
        self.selected=0
        self.bounds=None

    def apps(self):
        return ('Missions','Scanner','Jobs','Career','Calendar',
                'Rainier walk' if self.depth else 'Pocket','Arcade','Back')

    def button(self,b):
        if self.calendar:
            if b in (1,6,0):self.calendar=None
            elif b in (11,12,13,14):self.calendar.key('left' if b in (11,13) else 'right')
            return
        if b in (11,12):
            self.selected=(self.selected+(1 if b==12 else -1))%len(self.apps())
            return
        if b not in (0,1,6,13,14):return
        name='Back' if b in (1,6,13) else self.apps()[self.selected]
        if name=='Calendar':self.calendar=CalendarView()
        elif name=='Arcade':
            from pnw.pocket_arcade import Switchyard
            self.menu.game=Switchyard()
        elif name=='Pocket':self.depth=1;self.selected=0
        elif name=='Back' and self.depth:self.depth=0;self.selected=5
        else:
            self.menu.phone=None
            if name=='Rainier walk':self.menu.view.resume_game()
            elif name!='Back':
                self.menu.selected=self.menu.rows().index(name)
                self.menu.activate()

    def tap(self,x,y):
        if not self.bounds:return
        a,b,w,h=self.bounds
        if not (a<=x<a+w and b<=y<b+h) or y<b+1:self.button(1)
        elif self.calendar:self.button(1 if y>=b+h-3 else 13 if x<a+w/2 else 14)
        else:
            i=int((y-b-3)//2)
            if 0<=i<len(self.apps()):self.selected=i;self.button(0)

    def draw(self,ink,width,height):
        now=time.time()
        date,clock=self.clock.read(now)
        ink.fill((0,0,width,height),0x06151E88)
        for depth in range(self.depth+1):
            w,h=min(44-6*depth,width-2),min(22-2*depth,height-2)
            a,b=(width-w)//2,(height-h)//2
            ink.fill((a-.8,b-.45,w+1.6,h+.9),0x080D14FF)
            ink.fill((a,b,w,h),0x11272CFF)
            if self.calendar and depth==self.depth:
                title='Calendar'
                lines=('',*self.calendar.lines(now),'',' Enter to close')
            else:
                title='Pocket'
                lines=(f' {date}   {clock}    ${self.menu.view.wallet}','',
                       *(s for app in self.apps() for s in ('   '+app,'')))
                ink.fill((a+1,b+3+2*self.selected,w-2,1.6),0x325D56FF)
                ink.fill((a+1,b+3+2*self.selected,.4,1.6),0xFFC865FF)
            for i,line in enumerate(desktop(w,h,title,lines)):
                ink.label(a,b+i,line,0x76E1D9 if i in (0,h-1) else 0xF1EFDC)
            self.bounds=a,b,w,h
