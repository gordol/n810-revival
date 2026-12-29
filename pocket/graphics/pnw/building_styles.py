"""Illustrative frontage treatments on mapped footprints, shared by walking and flight."""
from functools import lru_cache
import json
import math
import zlib
from pathlib import Path

from pnw.terrain import location

PALETTES = {
    'ribbon': ((.70,.67,.60),(.62,.57,.48),(.59,.57,.52),(.52,.49,.44)),
    'curtain_wall': ((.33,.42,.48),(.48,.55,.57),(.41,.48,.55),(.35,.48,.46)),
    'plain': ((.63,.59,.53),(.49,.51,.53),(.51,.41,.34),(.60,.62,.60)),
    'merchant': ((.57,.32,.23),(.49,.26,.21),(.64,.43,.30),(.55,.38,.32)),
    'warehouse_row': ((.46,.25,.18),(.56,.34,.22),(.48,.31,.26),(.60,.42,.27)),
    'retail': ((.77,.71,.59),(.64,.64,.55),(.83,.78,.68),(.68,.57,.46)),
    'alpine': ((.94,.84,.65),(.90,.73,.52),(.88,.89,.78),(.88,.69,.62)),
}
FINISH = {'brick':(.52,.30,.23),'wood':(.55,.44,.33),'timber':(.55,.44,.33),
          'stone':(.54,.52,.48),'metal':(.55,.59,.60),'concrete':(.62,.61,.58),
          'plaster':(.82,.77,.68),'stucco':(.81,.75,.65),'glass':(.51,.60,.63)}
ROOFS = {'asphalt_shingle':(.22,.23,.24),'shingles':(.32,.33,.31),'wood_shingles':(.40,.32,.25),
         'glass':(.39,.53,.59),'grass':(.27,.39,.19),'plants':(.24,.36,.21),
         'metal':(.45,.49,.48),'slate':(.27,.29,.31),'tiles':(.51,.29,.19),
         'concrete':(.54,.53,.49),'copper':(.36,.49,.43),'tar_paper':(.25,.25,.24)}


@lru_cache(maxsize=1)
def district_cells():
    cells = {}
    path = Path(__file__).resolve().parents[1]/'assets/building-frontages.json'
    for row in json.loads(path.read_text()):
        a,b = (location('sound',*row[key]) for key in ('start','end'))
        length = math.dist(a,b)
        dx,dz = (b[0]-a[0])/length,(b[1]-a[1])/length
        width = row['half_width_m']
        for i in range(math.floor((min(a[0],b[0])-width)/512),math.floor((max(a[0],b[0])+width)/512)+1):
            for j in range(math.floor((min(a[1],b[1])-width)/512),math.floor((max(a[1],b[1])+width)/512)+1):
                cells.setdefault((i,j),[]).append((a,dx,dz,length,width,row['style']))
    return cells


def district(x,z):
    for (ax,az),dx,dz,length,width,style in district_cells().get((math.floor(x/512),math.floor(z/512)),()):
        if 0 <= (x-ax)*dx+(z-az)*dz <= length and abs((x-ax)*dz-(z-az)*dx) <= width:
            return style
    return 'plain'


def frontage(tags,x,z,height,kind):
    use = tags.get('use','')
    if kind != 'building' or tags.get('home') or use not in ('','retail','commercial','office','mixed_use'):
        return 'plain'
    if height<4.5:return 'plain'
    year = str(tags.get('year',''))[:4]
    # Prefer explicit construction evidence to a district-wide fallback.
    # Don't infer glass just because an unclassified building is tall.
    if use in ('office','commercial'):
        if tags.get('wall_material')=='glass':return 'curtain_wall'
        if year.isdecimal() and not tags.get('wall_material'):
            if 1940<=int(year)<1980:return 'ribbon'
            if 1980<=int(year) and height>=12:return 'curtain_wall'
    if height>26:return 'plain'
    if year.isdecimal() and 1800 <= int(year) < 1940:
        return 'merchant'
    local = district(x,z)
    if local != 'plain':
        return local
    return 'retail' if use == 'retail' else 'plain'


@lru_cache(maxsize=256)
def mapped_color(value):
    if not isinstance(value,str) or not value:return None
    from PIL import ImageColor
    try:
        rgb=ImageColor.getrgb(value.strip().replace('_','').replace(' ',''))
    except ValueError:return None
    return tuple(c/255 for c in rgb[:3])


def wall_color(tags,fallback):
    return mapped_color(tags.get('wall_color')) or FINISH.get(tags.get('wall_material'),fallback)


def roof_color(tags,fallback):
    return mapped_color(tags.get('roof_color')) or ROOFS.get(tags.get('roof_material'),fallback)


COURSES = {
    'ribbon': ((.14,.47,(.32,.31,.29)),),
    'curtain_wall': ((.12,.37,(.28,.34,.36)),),
    'merchant': ((.22,.48,(.76,.66,.54)),(.64,.72,(.42,.32,.27))),
    'warehouse_row': ((.10,.25,(.44,.32,.25)),(.44,.54,(.68,.55,.41))),
    'retail': ((.17,.82,(.33,.40,.40)),),
}


def facade_grade(points,ground):
    """One level datum around the footprint, including uphill mid-wall crests."""
    highest=max(ground(*p) for p in points)
    for (x,z),(u,v) in zip(points,points[1:]+points[:1]):
        count=min(16,math.ceil(math.hypot(u-x,v-z)/5.))
        for i in range(1,count):
            highest=max(highest,ground(x+(u-x)*i/count,z+(v-z)*i/count))
    return highest


# Each style has a preferred floor pitch in metres. The shader decodes these
# three contiguous groups (.226-.229, .310-.317 and .326-.330) in this order.
_BAYS=(.226,.227,.228,.229,.310,.311,.312,.313,.314,.315,.316,.317,.326,.327,.328,.329,.330)
_PITCH=(3.15,3.65,3.15,3.65,3.8,3.5,3.45,3.15,3.15,3.05,4.25,3.65,3.3,3.3,3.3,3.1,3.35)
_WINDOW_CODES={m:((96+i)/256+32/65536,pitch) for i,(m,pitch) in enumerate(zip(_BAYS,_PITCH))}


def floor_pitch(span,preferred,levels=0):
    if levels and 2.1<=span/levels<=9.:return span/levels
    return span/min(220,max(1,round(span/preferred)))


def window_levels(material,grade,top,vertices,levels=0):
    """Fit complete rows between plinth and cornice, with no extra triangles.

    A float carries the style and fractional floor (-32..223) to the vertex
    shader. Negative coordinates form a solid skirt on the downhill side.
    """
    code=_WINDOW_CODES.get(round(material,3))
    if code is None:return material
    origin,pitch=code
    start=grade+.32
    span=top-start
    if span<2.1:return 0.
    scale=1/(floor_pitch(span,pitch,levels)*65536)
    return tuple(origin+max(-31/65536,(p[1]-start)*scale) for p in vertices)


def wall_face(a,b,high_a,high_b,color,material,courses,face,grade=None,levels=0):
    # Split the wall itself. Centimetre offsets on an overlaid panel disappear
    # in single-precision meshes far from the regional origin.
    peak=high_a[1]
    if courses and peak-max(a[1],b[1])>courses[-1][1]:
        # A cornice is close-up detail. Fit it above the last pane without
        # moving any window when the untrimmed distance mesh is exchanged.
        scale=1.
        code=_WINDOW_CODES.get(round(material,3))
        if grade is not None and code and peak-grade>=2.42:
            gap=.065 if round(material,3) in (.227,.229) else .14
            scale=min(1.,gap*floor_pitch(peak-grade-.32,code[1],levels)/courses[-1][1])
        for upper,lower,tone in courses:
            upper*=scale
            lower*=scale
            u=(a[0],peak-upper,a[2]);v=(b[0],peak-upper,b[2])
            face((u,v,high_b,u,high_b,high_a),color,0.)
            low=(a[0],peak-lower,a[2]);end=(b[0],peak-lower,b[2])
            face((low,end,v,low,v,u),tone,0.)
            high_a,high_b=low,end
    # A downhill foundation should read as masonry, with the sill
    # at one level across the facade. Split the wall, avoiding coplanar trim.
    if courses and grade is not None and grade-min(a[1],b[1])>1.35 and grade+.2<high_a[1] and grade>=max(a[1],b[1]):
        l=(a[0],grade+.16,a[2]);r=(b[0],grade+.16,b[2])
        face((a,b,r,a,r,l),tuple(.24+.34*c for c in color),ASHLAR)
        a,b=l,r
    vertices=(a,b,high_b,a,high_b,high_a)
    if grade is not None:material=window_levels(material,grade,peak,vertices,levels)
    face(vertices,color,material)


# Solid walls have modeled windows. The second group uses the same cladding
# with window bays in the shader. Keep these in sync with rainier_scene.h.
SHAKES,BRICK,ASHLAR,RENDER,PANELS=.321,.322,.323,.324,.325
CLADDING={'vinyl':.284,'shingles':SHAKES,'wood_shingles':SHAKES,'brick':BRICK,'stone':ASHLAR,
          'stucco':RENDER,'plaster':RENDER,'concrete':PANELS,'concrete_plates':PANELS}
GLAZED={.284:.313,SHAKES:.326,BRICK:.327,ASHLAR:.328,RENDER:.329,PANELS:.330}


def commercial_roof(tags,seed):
    colors=((.42,.43,.42),(.31,.34,.35),(.51,.49,.44),(.37,.38,.34),(.56,.57,.55))
    return roof_color(tags,colors[(seed//47)%len(colors)])


def wall_material(tags,style,height,a,b,seed=0):
    material=tags.get('wall_material')
    if style=='ribbon' and not material:return .312
    if material=='glass' or style=='curtain_wall':return .229 if abs(b[0]-a[0])>=abs(b[1]-a[1]) else .227
    if material in ('wood','timber'):return .313
    if material=='metal' or (not material and tags.get('use')=='industrial'):return .283
    if material in CLADDING:
        # Retain the distinctive arched and loft openings on historic masonry.
        if style=='civic' and material=='stone':return .316
        if material=='brick' and style in ('loft','walkup','warehouse_row'):
            return {'loft':.317,'walkup':.315,'warehouse_row':.310}[style]
        return GLAZED[CLADDING[material]]
    if not material and 4.5<=height<=26:
        variant=(seed//29)%4
        if style=='retail':return (.311,.330,.329,.311)[variant]
        if style=='plain' and tags.get('use') in ('office','commercial','mixed_use'):
            return (.330,.328,.312,.329)[variant]
        if style=='plain' and not tags.get('use') and variant:return (.329,.327,.328)[variant-1]
    if style=='walkup':return .315
    if style=='civic':return .316
    if style=='loft':return .317
    if style=='warehouse_row':return .310
    if style=='retail' and material!='brick':return .311
    if style=='alpine' and material!='brick':return .314
    default=.229 if height>28 and material!='brick' else .228
    return default if abs(b[0]-a[0])>=abs(b[1]-a[1]) else default-.002


def finish(tags,style,x,z,height,seed):
    from pnw.town import local,accent
    context,era=local(x,z)[:2]
    override=mapped_color(accent(x,z,tags.get('osm')).get('wall_color'))
    if override:return wall_color(tags,override)
    palette=PALETTES[style]
    if style=='plain' and context:
        if height>=28:
            palette=((.19,.27,.32),(.52,.57,.57),(.24,.37,.41),(.61,.57,.50),
                     (.32,.32,.37),(.39,.49,.53),(.28,.39,.37),(.43,.33,.28))
        elif context=='works':palette=PALETTES['warehouse_row']
        elif context in ('main','courtyard') and era!='new':palette=PALETTES['merchant']
        elif era=='new':palette=PALETTES['curtain_wall']
        elif context=='garden':palette=((.44,.49,.44),(.70,.64,.50),(.50,.56,.55),(.60,.47,.37))
    return wall_color(tags,palette[(seed^(seed>>7))%len(palette)])


def skyline(points,top,height,seed,face):
    """Setbacks and roof plant on broad, flat towers. Stay within the roof."""
    if height<32 or len(points)>20:return
    cx=sum(x for x,z in points)/len(points)
    cz=sum(z for x,z in points)/len(points)
    radius=math.inf
    turn=0
    for (x,z),(u,v) in zip(points,points[1:]+points[:1]):
        length=math.hypot(u-x,v-z)
        if length<.1:continue
        d=((cx-x)*(v-z)-(cz-z)*(u-x))/length
        if d*turn<0:return
        turn=d
        radius=min(radius,abs(d))
    if not 5<radius<math.inf:return
    a,b=max(zip(points,points[1:]+points[:1]),key=lambda edge:math.dist(*edge))
    ux,uz=(b[0]-a[0])/math.dist(a,b),(b[1]-a[1])/math.dist(a,b)
    for level in range(1+(height>75 and seed%3!=0)):
        width=radius*(.68 if not level else .42)
        depth=width*(.48 if seed%2 else .86)
        rise=min(5.,height*.055) if not level else 2.4
        def ring(y):
            return [(cx+u*ux-v*uz,y,cz+u*uz+v*ux) for u,v in
                    ((-width,-depth),(width,-depth),(width,depth),(-width,depth))]
        lower=ring(top)
        top+=rise
        upper=ring(top)
        for i in range(4):
            l,r=lower[i-1],lower[i]
            s,t=upper[i],upper[i-1]
            face((l,r,s,l,s,t),(.24,.29,.31) if i%2 else (.35,.38,.38),.283)
        a,b,c,d=upper
        face((a,b,c,a,c,d),(.53,.54,.52),0.)


def sunshades(points,x,z,top,height,face,tags=None):
    """Fit fins to each surveyed edge, with a clear ground floor for entrances."""
    if height<5:return
    from pnw.town import accent
    recipe=accent(x,z,(tags or {}).get('osm'))
    if recipe.get('landmark')=='capitol' and height>15:
        from pnw.sound_landmarks import capitol
        capitol(x,z,top,face)
    tone=mapped_color(recipe.get('fins'))
    if not tone:return
    edges=list(zip(points,points[1:]+points[:1]))
    winding=1 if sum(a*d-b*c for (a,b),(c,d) in edges)>0 else -1
    bottom=top-min(7.,height-3.35)
    spacing=max(1.,sum(math.dist(a,b) for a,b in edges)/180)
    for (u,v),(a,b) in edges:
        length=math.hypot(a-u,b-v)
        if length<.6:continue
        dx,dz=(a-u)/length,(b-v)/length
        n=max(1,int(length/spacing))
        for j in range(n):
            t=(j+.5)*length/n
            left=u+t*dx+.035*winding*dz,v+t*dz-.035*winding*dx
            right=left[0]+.35*dx+.32*winding*dz,left[1]+.35*dz-.32*winding*dx
            l,r=(left[0],bottom,left[1]),(right[0],bottom,right[1])
            s,t=(right[0],top,right[1]),(left[0],top,left[1])
            face((l,r,s,l,s,t),tone,0.)


PALETTES.update(walkup=((.48,.26,.20),(.58,.45,.34),(.52,.42,.35),(.72,.61,.46)),
                civic=((.73,.69,.60),(.65,.61,.53),(.75,.68,.54)),
                loft=((.41,.24,.20),(.55,.33,.24),(.52,.40,.32)))
COURSES.update(walkup=((.13,.32,(.34,.30,.28)),(.34,.47,(.78,.68,.54))),
               civic=((.15,.44,(.72,.67,.58)),(.52,.71,(.51,.46,.40))),
               loft=((.17,.64,(.43,.37,.32)),))


def feature_seed(tags,fallback):
    """Keep inferred choices stable across geometry edits and process restarts."""
    key=tags.get('osm')
    return zlib.crc32(key.encode('utf8')) if key else fallback


def facade(tags,x,z,height,kind):
    style=frontage(tags,x,z,height,kind)
    if kind!='building' or height<4:return style
    use=tags.get('use')
    if use in ('government','civic','courthouse','museum','library','university','church'):return 'civic'
    if use in ('apartments','residential','dormitory','terrace','townhouse'):return 'walkup'
    if style=='merchant' and height>7:return 'loft'
    if style!='plain' or height>26 or use or tags.get('wall_material'):return style
    from pnw.town import local
    area,era=local(x,z)[:2]
    if area in ('main','works') or era=='historic':return 'loft'
    if area in ('courtyard','garden','residential'):return 'walkup'
    return style


def cottage(kind,tags,points,height):
    from pnw.building_profile import MANUFACTURED
    if kind=='house' or tags.get('home') or tags.get('use') in MANUFACTURED or tags.get('use')=='farm':return True
    if height<=16 and tags.get('use') in ('residential','apartments','townhouse','terrace','semidetached_house','duplex'):
        return True
    if kind!='building' or tags.get('use') or not 3.6<=height<=9:return False
    # Old scenery often has only a footprint. Infer modest homes in surveyed
    # residential blocks, keeping large halls, narrow sheds and businesses out.
    xs,zs=zip(*points)
    if max(max(xs)-min(xs),max(zs)-min(zs))>29:return False
    area=abs(sum(a*d-c*b for (a,b),(c,d) in zip(points,points[1:]+points[:1])))*.5
    if not 55<=area<=305:return False
    from pnw.town import local
    return local(*points[0])[0] in ('garden','residential','courtyard')
