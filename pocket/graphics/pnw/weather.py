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
