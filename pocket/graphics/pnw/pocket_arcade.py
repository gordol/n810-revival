"""Switchyard, a local pocket puzzle. Every board can be cleared by reversing its scramble."""
from random import Random


class Switchyard:
    def __init__(self,host=None):
        self.host=host
        self.won=False
        self.level=0
        self.tiles=[]
        self.next_board()

    def next_board(self):
        self.level+=1
        self.size=min(6,3+(self.level-1)//3)
        self.cursor=self.size**2//2
        self.board=0
        self.turns=0
        rng=Random(8761+self.level)
        for i in rng.sample(range(self.size**2),min(self.level+1,self.size**2-1)):
            self.flip(i)
        if not self.board:self.flip(0)

    def flip(self,i):
        n=self.size
        self.board^=1<<i
        if i%n:self.board^=1<<(i-1)
        if (i+1)%n:self.board^=1<<(i+1)
        if i>=n:self.board^=1<<(i-n)
        if i<n*(n-1):self.board^=1<<(i+n)

    def button(self,menu,b):
        n=self.size
        if b in (1,6):
            menu.game=None
            if not (menu.phone or menu.console):menu.view.resume_game()
        elif b==0:
            if self.board:
                self.flip(self.cursor)
                self.turns+=1
                if not self.board and self.host and not self.won:
                    from pnw import neighbors
                    neighbors.bond(menu.view,self.host)
                    self.won=True
            else:self.next_board()
        elif b in (11,12):self.cursor=(self.cursor+(-n if b==11 else n))%(n*n)
        elif b in (13,14):self.cursor=self.cursor//n*n+(self.cursor+(-1 if b==13 else 1))%n

    def tap(self,menu,x,y):
        if y<3:self.button(menu,1)
        elif not self.board:self.next_board()
        else:
            for i,(u,v,w,h) in enumerate(self.tiles):
                if u<=x<u+w and v<=y<v+h:
                    self.cursor=i
                    self.button(menu,0)
                    return

    def draw(self,ink,w,h):
        ink.fill((0,0,w,h),0x060E19F8)
        ink.label(2,1,'S W I T C H Y A R D',0x71F2D6)
        if self.host:
            from pnw.residents import resident
            text=resident(self.host).name+(' · Friendship +1' if self.won else ' · Game night')
            ink.label(23,1,text,0xF8CA74)
        ink.label(w-8,1,'Exit',0xFFD177)
        n=self.size
        size=min((h-9)/n,(w-4)/(2*n))
        self.tiles=[]
        ink.label(2,3,f'Yard {self.level:02}    Moves {self.turns}    Lit {self.board.bit_count()}',0xE4F2FA)
        for i in range(n*n):
            x,y=w/2-size*n+(i%n)*2*size,5+(i//n)*size
            self.tiles.append((x,y,size*2,size))
            if i==self.cursor:ink.fill((x,y,size*2,size),0x6FF4D8FF)
            on=self.board&(1<<i)
            ink.fill((x+.35,y+.16,2*size-.7,size-.32),0xDB7730FF if on else 0x163042FF)
            ink.label(x+size-.5,y+size/2-.5,'+' if on else '-',0xFFF3CA if on else 0x6C94A6)
        ink.label(2,h-3,('Turn off every light' if self.board else 'Yard clear! Enter for next yard'),0xFFD177)
        ink.label(2,h-1.7,'Tap or Enter flips a cross · arrows move'[:w-4],0xBCDED9)
