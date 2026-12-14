"""One temporary game-world outage. No edits to the underlying scenery."""
import math


def trip(view,x,z,*,ai=False,cause='local',circuit=None):
    from pnw.service_grid import Circuit
    view.circuit=circuit or Circuit(getattr(view,'neighborhood',None),(x,z))
    view.outage_cause=cause
    sites=getattr(getattr(view,'neighborhood',None),'utility_sites',())
    view.fallen_line=next((p for p in sites if math.hypot(x-p[0],z-p[1])<1.5),None)
    view.ai_outage=ai
    view.outage=(x,z,view.age)


def restore(view):
    if zone(view)[2]:view.restored=(*view.outage[:2],view.age)
    view.outage=None
    view.circuit=None
    view.ai_outage=False
    view.fallen_line=None


def damage(view,position):
    from pnw.street_jobs import mayhem_mode
    if not mayhem_mode():return False
    sites=getattr(view.neighborhood,'utility_sites',())
    site=next((p for p in sites if math.dist(position,p)<.75),None)
    if not site:return False
    if not dark(view,*site):trip(view,*site,cause='damage')
    return True


def actors(view,x,z,ground):
    point=getattr(view,'fallen_line',None)
    if point and zone(view)[2] and math.dist(point,(x,z))<100:
        a,b=point
        yield 80,a,ground(a,b),b,0.,view.age%1,0


def remaining(view):
    state=getattr(view,'outage',None)
    if not state or view.age<state[2]:return 0
    # Give slower walkers time to complete an accepted dispatch. Reopening
    # the menu or abandoning the job cannot extend this deadline again.
    return max(0.,state[2]+(300 if view.circuit.assigned else 120)-view.age)


def zone(view):
    if remaining(view):return view.outage[0],view.outage[1],True
    return 0.,0.,False


def dark(view,x,z):
    return zone(view)[2] and view.circuit.dark(x,z)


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
