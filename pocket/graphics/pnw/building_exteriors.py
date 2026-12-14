"""Exterior finishes for mapped buildings. Coordinates are world metres."""
from pnw import building_styles,building_profile
import math
from pnw.roof_form import mapped_roof,roof_cap
from pnw.homes import ROOF_MATERIAL


def warehouse(ring,triangles,ground,face,height,seed,tags,detail,*,depot=None,opened=False):
    cx=sum(x for x,z in ring)/len(ring)
    cz=sum(z for x,z in ring)/len(ring)
    top=ground(cx,cz)+height
    form=mapped_roof(ring,tags,top,height,bool(triangles))
    if form:top=form.eave
    color=building_styles.wall_color(tags,((.64,.65,.61),(.62,.52,.43),(.42,.52,.55))[seed%3])
    roof=building_styles.commercial_roof(tags,seed)
    edges=list(zip(ring,ring[1:]+ring[:1]))
    dock=max((edge for edge in edges if not depot or edge!=depot.edge),key=lambda edge:math.dist(*edge))
    winding=1 if sum(x*v-z*u for (x,z),(u,v) in edges)>0 else -1
    material = tags.get('wall_material')
    finish = .284 if material in ('wood','timber') else .283
    if not material:finish=(.283,.283,building_styles.PANELS,building_styles.BRICK)[(seed//17)%4]
    else:finish=building_styles.CLADDING.get(material,finish)
    grade=building_styles.facade_grade(ring,ground) if material=='glass' else None
    levels=building_profile.floors(tags)
    for a,b in edges:
        ax,az=a;bx,bz=b
        ay=ground(ax,az);by=ground(bx,bz)
        lo=(ax,ay-1,az);end=(bx,by-1,bz);hi=(ax,top,az);far=(bx,top,bz)
        if opened and (a,b)==depot.edge:
            for start,end_at,sill in ((0.,depot.along-depot.width,-1.),
                                       (depot.along-depot.width,depot.along+depot.width,3.28),
                                       (depot.along+depot.width,math.dist(a,b),-1.)):
                def corner(t):
                    x,z=depot.point(t-depot.along if winding>0 else depot.along-t,0)
                    return (x,ground(x,z)+sill,z),(x,top,z)
                l,p=corner(start)
                r,q=corner(end_at)
                face((l,r,q,l,q,p),color,finish)
            continue
        if grade is not None:
            glass=building_styles.wall_material(tags,'plain',height,a,b)
            building_styles.wall_face(lo,end,hi,far,color,glass,(),face,grade,levels)
        else:face((lo,end,far,lo,far,hi),color,finish)
        span=math.dist(a,b)
        if not detail or (a,b)!=dock or span<10 or height<4:continue
        ux,uz=(bx-ax)/span,(bz-az)/span
        def panel(l,r,h1,h2,depth,tone,material=0.):
            points=[]
            for t,h in ((l,h1),(r,h1),(r,h2),(l,h2)):
                x,z=ax+ux*t,az+uz*t
                points.append((x+winding*uz*depth,min(top-.1,threshold+h),z-winding*ux*depth))
            p,q,s,t=points
            face((p,q,s,p,s,t),tone,material)
        count=min(6,max(1,int(span/11)))
        for i in range(count):
            center=span*(i+.5)/count
            threshold=ground(ax+ux*center,az+uz*center)
            panel(center-1.9,center+1.9,.15,3.7,.05,(.20,.23,.23))
            panel(center-1.6,center+1.6,.35,3.5,.08,(.47,.50,.49))
            panel(center-1.6,center+1.6,2.5,2.83,.10,(.25,.31,.32))
            panel(center-.49,center+.49,3.75,3.9,.16,(.84,.81,.67),.293)
            for side in (-1,1):
                jamb=center+side*1.74
                panel(jamb-.10,jamb+.10,.12,1.22,.12,(.89,.62,.10))
    if form:
        roof_cap(form,ring,triangles,face,color,roof,ROOF_MATERIAL)
    else:
        for tri in triangles:face([(x,top,z) for x,z in tri],roof,0.)
