"""One temporary game-world outage. No edits to the underlying scenery."""
import math


def trip(view,x,z,*,ai=False):
    view.ai_outage=ai
    view.outage=(x,z,view.age+120.)


def zone(view):
    state=getattr(view,'outage',None)
    if state and 0<state[2]-view.age<=120.:return state[0],state[1],65.
    return 0.,0.,0.


def dark(view,x,z):
    a,b,r=zone(view)
    return bool(r and math.hypot(x-a,z-b)<r)


def relay(room):
    return room.point(room.width-.52,-.47)


def nearby(view):
    if not view.camera or not view.neighborhood:return
    from pnw.street_jobs import mayhem_mode
    if not mayhem_mode():return
    for room in getattr(view.neighborhood,'doors',()):
        if room.kind=='bank' and math.dist(view.camera[:2],relay(room))<1.34:return room


def cabinet(room,ground,face):
    from pnw.roadside_places import furniture
    box=furniture(*relay(room),ground,face,-room.nz,room.nx)
    box(0,0,.64,.49,.04,1.36,(.24,.32,.30))
    box(0,0,.55,.52,.81,1.18,(.11,.15,.16))
    box(0,0,.24,.54,.91,1.05,(.95,.67,.19),.247)
