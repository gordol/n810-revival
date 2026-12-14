"""Shared sky controls in native renderer index order."""
TIMES=('Day','Dusk','Night','12-minute cycle')
SEASONS=('Summer','Autumn','Winter','Spring')
WEATHER=('Clear','Mist','Showers','Overcast','Dense fog','Downpour','Snow flurries')
WIND_GAIN=(.46,.36,.61,.50,.29,.80,.40)


from functools import lru_cache
import math


@lru_cache(maxsize=1)
def shoreline_banks():
    from pnw.terrain import location
    # Elliott Bay, Commencement Bay, Sinclair Inlet and Lake Washington.
    return [(*location('sound',lat,lon),radius) for lat,lon,radius in
            ((47.603,-122.370,4400),(47.280,-122.424,4300),
             (47.546,-122.640,3900),(47.601,-122.251,3400))]


def marine_fog(x,z,elevation,age,weather):
    if weather not in (1,3) or elevation>=180:return 0.
    strength=0.
    for i,(cx,cz,radius) in enumerate(shoreline_banks()):
        phase=age/165.+i*2.3
        distance=math.hypot(x-cx-640*math.sin(phase),z-cz-310*math.cos(phase))
        edge=max(0.,1.-distance/radius)
        strength=max(strength,edge*edge*(3.-2.*edge)*(.5+.5*math.cos(phase))**2)
    return strength*max(0.,min(1.,(180-elevation)/130))


# The simulation and the local paper read the same seasonal sequence. Keep
# Auto out of WEATHER, whose indices also address shaders and sound tables.
FRONT_SECONDS=120
FRONTS=(
    (0,3,1,0,3,2,3,0,1),
    (1,3,2,5,2,3,0,1,4),
    (3,6,1,4,3,2,3,6,0),
    (0,3,2,3,1,2,5,2,3),
)


def front(season,age):
    sequence=FRONTS[season]
    return sequence[int(age//FRONT_SECONDS)%len(sequence)]


def weather_name(view):
    name=WEATHER[getattr(view,'weather',0)]
    return 'Auto · '+name if getattr(view,'auto_weather',False) else name


def cycle_weather(view,direction):
    index=len(WEATHER) if getattr(view,'auto_weather',False) else view.weather
    index=(index+direction)%(len(WEATHER)+1)
    view.auto_weather=index==len(WEATHER)
    view.weather=front(view.season,view.age) if view.auto_weather else index


def forecast(view):
    if not view.auto_weather:return 'Steady conditions expected'
    left=math.ceil(FRONT_SECONDS-view.age%FRONT_SECONDS)
    next_sky=front(view.season,view.age+FRONT_SECONDS)
    later=front(view.season,view.age+2*FRONT_SECONDS)
    return f'{WEATHER[next_sky]} in {left}s, then {WEATHER[later].lower()}'
