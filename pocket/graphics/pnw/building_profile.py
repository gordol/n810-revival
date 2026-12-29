"""Resolve surveyed building dimensions once, while baking scenery."""
import math
import re

from pnw.roof_form import axes,PITCHED

# Typical floor spacing for missing heights, in metres. Use the structural
# type independently of a tenant that may only occupy the ground floor.
STOREYS={
    'warehouse':6.,'industrial':5.5,'factory':5.5,'manufacture':5.5,
    'retail':4.35,'supermarket':5.,'commercial':3.8,'office':3.65,
    'school':3.6,'hospital':3.8,'college':3.6,'university':3.6,'library':4.,'hotel':3.5,'garage':2.8,'shed':2.5,'barn':4.,
}
MANUFACTURED={'static_caravan','mobile_home','manufactured_home'}
LOW_RISE={'farm','detached','house','semidetached_house','cabin','bungalow','terrace','barn'}
MATERIALS={'cement_block':'concrete','concrete_block':'concrete','sandstone':'stone',
           'limestone':'stone','brick_facade':'brick','steel':'metal','aluminium':'metal',
           'timber_framing':'timber','roof_tiles':'tiles','clay_tiles':'tiles',
           'asphalt_shingles':'asphalt_shingle','wood_shingle':'wood_shingles'}
LENGTH=re.compile(r"""(\d*\.?\d+)\s*(m|meters?|metres?|ft|feet|'|′)?(?:\s*(\d*\.?\d+)\s*(?:in|"|″))?""")


def number(value,limit):
    try:n=float(value)
    except (ValueError,TypeError,OverflowError):return
    if 0<=n<=limit:return n


def metres(value):
    if value is None:return
    m=LENGTH.fullmatch(str(value).lower().strip())
    if not m:return
    n,unit,inches=m.groups()
    feet=unit in ("'",'′','ft','feet')
    if inches and (not feet or float(inches)>=12):return
    n=(float(n)+float(inches or 0)/12)*.3048 if feet else float(n)
    if n<500:return n


def dimensions(props,ring,tags,use):
    """ring is in decimetres. OSM height includes the roof, building:levels excludes it."""
    for k in ('wall_material','roof_material'):
        if k in tags:
            value=str(tags[k]).strip().lower().replace(' ','_')
            tags[k]=MATERIALS.get(value,value)
    if use in MANUFACTURED:
        tags.setdefault('basement','no')
        tags.setdefault('wall_material','metal')
        if not (props.get('roof:height') or props.get('roof:angle') or tags.get('roof_levels')):
            tags.setdefault('roof','flat')
    levels=number(props.get('building:levels') or props.get('num_floors'),150)
    height=metres(props.get('height')) or metres(props.get('building:height'))
    if height and height<=1:height=None
    if levels:tags['levels']=str(props.get('building:levels') or props.get('num_floors'))
    surveyed=bool(height or levels)
    pitch=STOREYS.get(use,3.15)
    walls=min(480.,levels*pitch) if levels else 0.
    roof_levels=number(tags.get('roof_levels'),12)
    rise=metres(props.get('roof:height'))
    angle=number(props.get('roof:angle'),85)
    shape=tags.get('roof')
    if not shape and (rise or roof_levels or angle or (levels and use in LOW_RISE)):
        shape='gabled'
        tags['roof']=shape
    if shape in PITCHED:
        if rise is None and angle:
            _,_,half=axes(ring,tags)
            rise=half*.1*math.tan(math.radians(angle))*(2 if shape in ('shed','skillion') else 1)
        if rise is None and roof_levels:rise=roof_levels*2.65
        if rise is None and levels:
            _,_,half=axes(ring,tags)
            rise=min(4.,half*.042)
            if height:rise=min(rise,max(0.,height-levels*2.45))
        if rise is not None:
            # Reject inconsistent combinations which would invert a wall.
            limit=max(0.,height-min(2.5,height*.75)) if height else 499.-(walls or 5.)
            rise=round(min(rise,limit),2)
            tags['roof_height']=rise
    else:rise=0.
    if not height:
        if walls:height=walls+(rise or 0.)
        elif rise:height=min(499.,(pitch if use in LOW_RISE else 5.)+rise)
        elif use in MANUFACTURED:height=3.35
        else:height={'roof':4.8,'shed':2.5,'garage':3.,'garages':3.}.get(use,7.5)
    return round(max(1.,height),2),surveyed


def floors(tags):
    levels=number(tags.get('levels'),150)
    return int(levels) if levels and levels>=1 else 0
