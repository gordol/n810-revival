"""A compact indoor arcade for surveyed shopping centres with no floor plan."""
from pnw.professions import Labor
from pnw.shop_floor import fixtures,merchandise,INK,CREAM,OAK,WHITE,APPLE,GREEN,AMBER,BLUE
from pnw.block_jobs import Round,Stop


def counters(room):
    for side,name,color in ((-1,'APPAREL',BLUE),(1,'CAFE',GREEN),(0,'PICKUP',INK)):
        yield side*(room.width-1.19),room.depth-1.73 if not side else 3.55,name,color


def pickup(room):
    stops=[Stop(room,'Collect shirt' if u<0 else 'Collect lunch' if u else 'Hand over order',
                room.point(u,d-.83)) for u,d,name,color in counters(room)]
    return Round('Mall runner',stops,Labor('43-5021.00',30),room)


def clearance(room,x,z):
    u,d=room.local(x,z)
    for a,b,*_ in counters(room):
        if abs(a-u)<1.18 and b-.64<d<b+.64:
            if 1.18-abs(a-u)<.64-abs(b-d):u=a+(1.18 if u>a else -1.18)
            else:d=b+(.64 if d>b else -.64)
    return room.point(u,d)


def render(room,panel):
    box,label=fixtures(panel)
    for u,d,name,color in counters(room):
        box(u,d,.03,1.72,.62,.94,OAK)
        box(u,d,.97,1.83,.69,.08,CREAM)
        box(u,d,2.36,1.97,.73,.49,color)
        label(name,u,d-.37,2.47,1.78,.23)
        for sign in (-1,1):box(u+sign*.84,d+.26,1.05,.045,.045,1.32,INK)
        if u<0:
            for j in range(3):
                for i,c in enumerate((BLUE,WHITE,APPLE,CREAM)[:j+2]):
                    box(u-.49+.48*j,d,1.05+i*.065,.38,.39,.06,c)
        elif u>0:
            for i in range(4):merchandise(panel,box,u-.59+.20*i,d,1.05,'bottle',GREEN)
            merchandise(panel,box,u+.42,d,1.05,'loaf',AMBER)
        else:
            for side in (-1,1):
                box(side*.47,d,1.05,.43,.37,.28,AMBER)
                box(side*.47,d,1.33,.05,.375,.01,CREAM)
    box(0,room.depth-.04,0,2*room.width,.08,3.28,CREAM)
