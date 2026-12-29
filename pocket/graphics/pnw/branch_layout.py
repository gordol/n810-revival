"""Door-relative metres shared by branch furniture, collision and walking routes."""
import math


def desk(room):
    """Counter centre and half extents. Leave a walk-in passage at the right."""
    w=room.width
    if room.depth>=7:
        return -.66,4.65,w-.96,.43
    return -.54,1.99,min(1.66,w-.60),.36


def behind(room):
    return desk(room)[1]+1.07


def passage(room):
    u,d,half,_=desk(room)
    return (u+half+room.width)*.5


def scale(room):
    return .64-room.width,max(6.84,room.depth-2.9)


def bays(room):
    # Back faces open onto the mailroom. Fronts face the public lobby.
    u,d,half,_=desk(room)
    for i in range(3):yield u+half-2.17+.85*i,d


def terminals(room):
    for i in (-1,0,1):
        yield i*1.08-room.width*.47,room.depth-.61


def reading_table(room):
    return .54*room.width,room.depth-1.85


def stacks(room):
    """Return gondola centres and half extents, leaving cross aisles at both ends."""
    end=room.depth-4.05
    for i in (-1,0,1):
        yield i*room.width*.56,(3.78+end)/2,.34,(end-3.78)/2


def blocks(room):
    w=room.width
    if room.front_desk:
        yield 0.,1.95,.32*w,.36
        yield 0.,3.83,w-.15,.35
    elif room.kind=='bank':
        yield desk(room)
        if room.depth>=7:yield -w+.53,2.,.44,1.34
    elif room.kind=='post_office' and room.depth>=9:
        yield desk(room)
        yield *scale(room),.55,.56
        yield 0.,room.depth-.45,w-.13,.43
    elif room.kind=='library' and room.depth>=9:
        yield from stacks(room)
        yield -w+1.18,1.58,.41,.41
        yield -.47*w,room.depth-.98,1.66,.93
        u,d=reading_table(room)
        yield u,d,1.18,1.22
    else:
        yield (1.18-w,1.46,.4,.4) if room.kind=='library' else (w-1.12,1.55,.48,.48)
        yield 0.,3.92,w,.55


def clearance(room,u,d):
    for a,b,half,length in blocks(room):
        du=half+.29-abs(u-a)
        dd=length+.29-abs(d-b)
        if min(du,dd)>0:
            if du<dd:u+=math.copysign(du,u-a)
            else:d+=math.copysign(dd,d-b)
    return room.point(u,d)


def pose(room,ground,identity,u,d,du,dd,phase=12.5):
    x,z=room.point(u,d)
    yaw=math.atan2(-room.nx,-room.nz)+math.atan2(du,dd)
    # The seated animation was authored for a saddle. Align the hips
    # with the chair seat, including the resident's native scale variation.
    offset=.505-.86*(.87+.016*((identity>>7)&15)) if phase==40. else 0.
    return 0,x,room.floor(ground,x,z)+.025+offset,z,math.degrees(yaw),phase,identity


def counter_clock(room,age):
    from pnw.market_life import shopper
    return divmod(age+shopper(room.name,3)%13,13.)


def visitors(room,age,ground,serving=None):
    from pnw.market_life import shopper
    def person(i,*args):return pose(room,ground,shopper(room.name,i%8+51),*args)
    if room.kind=='library':
        # Keep the centre terminal and the aisle nearest the cart free.
        u,d=next(terminals(room))
        yield person(1,u,d-.86,0,1,40.)
        u,d=reading_table(room)
        yield person(2,u+.32,d+.87,0,-1,40.)
        along=(age+shopper(room.name,7)%10)%18
        length=room.depth-7.83
        offset=min(length,along,18-along)
        moving=offset<length
        yield person(3,room.width*.56+1.,3.78+offset,
                     0 if moving else -1,(-1 if along>9 else 1) if moving else 0,
                     offset*9%12 if moving else 12.5)
        return
    u,d,_,_=desk(room)
    if room.depth<7:
        yield person(0,u-.45,d-.94,0,1)
        return
    # Follow the same entrance on the way in and out. Service ends every
    # 13 seconds, but a teller keeps the same customer throughout a ticket.
    lane=max(.95-room.width,u-(1.14 if room.kind=='bank' else 1.36))
    ahead=d-1.04
    n,t=counter_clock(room,age)
    if serving is not None:
        n=int((serving+shopper(room.name,3)%13)//13)
        t=8.
    for i in range(3):
        at=1.13*(i+max(0.,1.-max(0.,t-1.1)))
        yield person(int(n)+i,lane,ahead-at,0,1,t*10%12 if 1.1<t<2.1 else 12.5)
    def walk(i,elapsed,points):
        for (x,z),(a,b) in zip(points,points[1:]):
            distance=math.hypot(a-x,b-z)
            if elapsed<distance:
                f=elapsed/distance
                yield person(i,x+f*(a-x),z+f*(b-z),a-x,b-z,t*10%12)
                return
            elapsed-=distance
    yield from walk(int(n)-1,t,[(lane,ahead),(0.,ahead-.6),(0.,-1.25)])
    path=[(0.,-1.25),(0.,.27),(lane,ahead-3*1.13)]
    start=13.-sum(math.dist(a,b) for a,b in zip(path,path[1:]))
    if t>=start:yield from walk(int(n)+3,t-start,path)
