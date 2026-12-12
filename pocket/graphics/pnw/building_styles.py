"""Illustrative frontage treatments on mapped footprints, shared by walking and flight."""
from functools import lru_cache
import json
import math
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
ROOFS = {'metal':(.45,.49,.48),'slate':(.27,.29,.31),'tiles':(.51,.29,.19),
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


def wall_face(a,b,high_a,high_b,color,material,courses,face):
    # Split the wall itself. Centimetre offsets on an overlaid panel disappear
    # in single-precision meshes far from the regional origin.
    peak=high_a[1]
    if courses and peak-max(a[1],b[1])>courses[-1][1]:
        for upper,lower,tone in courses:
            u=(a[0],peak-upper,a[2]);v=(b[0],peak-upper,b[2])
            face((u,v,high_b,u,high_b,high_a),color,material)
            low=(a[0],peak-lower,a[2]);end=(b[0],peak-lower,b[2])
            face((low,end,v,low,v,u),tone,0.)
            high_a,high_b=low,end
    face((a,b,high_b,a,high_b,high_a),color,material)


def wall_material(tags,style,height,a,b):
    material=tags.get('wall_material')
    if style=='ribbon' and not material:return .312
    if material=='glass' or style=='curtain_wall':return .229 if abs(b[0]-a[0])>=abs(b[1]-a[1]) else .227
    if material in ('wood','timber'):return .313
    if material=='metal' or (not material and tags.get('use')=='industrial'):return .283
    if material in ('concrete','stone','plaster','stucco'):return .314
    if style=='warehouse_row':return .310
    if style=='retail' and material!='brick':return .311
    if style=='alpine' and material!='brick':return .314
    default=.229 if height>28 and material!='brick' else .228
    return default if abs(b[0]-a[0])>=abs(b[1]-a[1]) else default-.002
