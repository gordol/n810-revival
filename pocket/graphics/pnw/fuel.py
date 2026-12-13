"""Optional game economy. Tank capacity in US gallons, economy in miles/gallon."""
import math


EXCLUDED=(13,18,42,57)
TANKS={5:(28,14),10:(16,22),11:(95,8),12:(160,6),17:(26,17),19:(4,48),
       39:(5,23),40:(3,42),41:(10,20),43:(2,64),62:(45,10)}


def consume(car,distance):
    gallons,mpg=TANKS.get(car.actor_kind,(15,28))
    drag=1.+.28*max(0.,(car.speed/29.)**2-1.)
    car.fuel=max(0.,car.fuel-abs(distance)*drag/(1609.344*gallons*mpg))


def station(view):
    car=view.road
    if (not car or not car.fuel_use or car.actor_kind in EXCLUDED
            or getattr(car.bridge_roads,'deck',None) not in (None,-1)):return None
    return min((room for room in getattr(view.neighborhood,'counters',())
                if room.kind in ('fuel','travel_center')),
               key=lambda r:math.hypot(car.x-r.x,car.z-r.z),default=None)


def at_pump(view):
    car=view.road
    site=station(view)
    return bool(site and abs(car.speed)<.5 and math.hypot(site.x-car.x,site.z-car.z)<9.)


def refuel(view):
    if not at_pump(view):return 'Park beside a fuel pump'
    car=view.road
    capacity=TANKS.get(car.actor_kind,(15,28))[0]
    cost=(1.-car.fuel)*capacity*4
    if cost<.01:return 'Tank full'
    charge=min(view.wallet,math.ceil(cost))
    if not charge:return 'Refuel costs $4 per gallon'
    car.fuel=min(1.,car.fuel+charge/(4*capacity))
    view.wallet-=charge
    return f'Fuel {car.fuel:.0%} · paid ${charge} · wallet ${view.wallet}'


def gauge(view):
    car=view.road
    text=f'Fuel {car.fuel:.0%}'
    site=station(view)
    if site:
        distance=math.hypot(car.x-site.x,car.z-site.z)
        if distance<9.:return text+' · '+('Park to refuel' if abs(car.speed)>=.5 else 'Refuel · $4/gal')
        angle=math.atan2(site.x-car.x,site.z-car.z)-car.heading
        side=('ahead','right','behind','left')[round(angle*2/math.pi)%4]
        return f'{text} · Pump {distance:.0f} m {side}'
    return text+(' · Empty' if not car.fuel else ' · Low' if car.fuel<.15 else '')
