"""Short untimed climbing problems for the gym and the Pocket practice board."""
import random

from pnw.field_trips import NEIGHBORS,JULES,CLIMB,PRACTICE
from pnw.river_overlay import hit

ROWS=7
COLS=7


def holds(seed):
    # Each problem has a reachable line plus opportunities to take a shortcut.
    rng=random.Random(seed)
    column=COLS//2
    result=[{column}]
    for _ in range(ROWS-1):
        column=rng.choice([i for i in range(COLS) if 0<abs(i-column)<=2])
        result.append({column,*rng.sample(range(COLS),2)})
    return result


class Climb:
    def __init__(self,view,room=None):
        self.view=view
        self.gym=room
        self.seed=round(room.x+room.z) if room else 0
        self.level=0
        self.boxes=[]
        self.reset()

    def reset(self):
        self.holds=holds(self.seed+self.level)
        self.path=[COLS//2]
        self.cursor=COLS//2
        self.message='Reach up one row and across at most two holds'

    def hint(self):
        # Work backwards so advice never strands the player in a dead end.
        if len(self.path)==ROWS:return
        reach=self.holds[-1]
        for row in reversed(self.holds[len(self.path):-1]):
            reach={i for i in row if any(abs(i-j)<=2 for j in reach)}
        return next((c for c in sorted(reach) if abs(self.path[-1]-c)<=2),None)

    def move(self,column):
        if len(self.path)==ROWS:
            self.level+=1
            self.reset()
            return
        if column not in self.holds[len(self.path)] or abs(column-self.path[-1])>2:
            self.message='Out of reach · step back or choose another grip'
            return
        self.path.append(column)
        self.cursor=column
        self.message='Find a route to the top'
        circle=self.view.career.circle
        if len(self.path)==ROWS:
            self.message='Top! · A for the next route'
            if circle.remember(CLIMB if self.gym else PRACTICE):
                self.view.career.save(self.view)
                if self.gym:self.message='First climb with '+NEIGHBORS[circle.guest]+' · A for another'
        elif not any(abs(c-column)<=2 for c in self.holds[len(self.path)]):
            self.message='No way up here · step back'

    def button(self,menu,b):
        if b in (1,6):
            menu.game=None
            self.view.resume_game()
        elif b in (13,14):self.cursor=max(0,min(COLS-1,self.cursor+(1 if b==14 else -1)))
        elif b in (0,11):self.move(self.cursor)
        elif b==12 and 1<len(self.path)<ROWS:
            self.path.pop()
            self.cursor=self.path[-1]
            self.message='Try a different line'

    def tap(self,menu,x,y):
        if y<3:self.button(menu,1)
        elif len(self.path)==ROWS:self.move(0)
        else:
            for i,box in enumerate(self.boxes):
                if hit(box,x,y):
                    if i//COLS==len(self.path):self.move(i%COLS)
                    elif i//COLS==len(self.path)-2:self.button(menu,12)
                    break

    def draw(self,ink,w,h):
        circle=self.view.career.circle
        title=self.gym.name if self.gym else 'Pocket · Practice wall'
        if circle.guest is not None:title+=' · '+NEIGHBORS[circle.guest]
        ink.fill((0,0,w,h),0x101C22ED)
        ink.label(2,1,title[:w-12],0xD8F3DF)
        ink.label(w-7,1,'Exit',0xFFD17B)
        size=min((w-3)/(COLS*2),(h-8)/ROWS)
        row=len(self.path)
        self.boxes=[]
        tip=self.hint() if circle.guest==JULES else None
        for r in range(ROWS):
            y=4+(ROWS-r-1)*size
            for c in range(COLS):
                x=w/2+(c-COLS/2)*size*2
                tile=x,y,size*2,size
                self.boxes.append(tile)
                active=r==row and c==self.cursor
                ink.fill(tile,0x39566CFF if active else 0x233340FF if r%2 else 0x21303BFF)
                if c not in self.holds[r]:continue
                used=r<row and self.path[r]==c
                color=0xFFCB6FFF if used else 0x78D5B5FF if r==row and abs(c-self.path[-1])<=2 else 0xA5B5C2FF
                if r==row and c==tip:color=0xF88ABCFF
                for j,width in enumerate((.35,.54,.64,.6,.42)):
                    ink.fill((x+size*(1-width+(j-2)*.036),y+size*(.22+j*.112),size*2*width,size*.12),color)
                if used and r==row-1:ink.label(x+size-.5,y+(size-1)/2,'@',0x1C292B)
        message=self.message
        if circle.guest==JULES and row<ROWS:
            message='Jules · try the pink hold' if tip is not None else 'Jules · step back one hold'
        ink.label(2,h-3,message[:w-4],0xFFD17B)
        ink.label(2,h-1.6,'Left/right · A reach · Down undo · B exit'[:w-4],0xD8F3DF)
