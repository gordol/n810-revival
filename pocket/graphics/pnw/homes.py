"""Seeded residential exteriors on surveyed footprints."""
import math
from pnw import building_styles,building_profile
from pnw.building_styles import SHAKES,BRICK,ASHLAR,RENDER,PANELS
from pnw.roof_form import RoofForm


# Dedicated material identifies a load-bearing pitched roof to the collision index.
ROOF_MATERIAL=.001
SNOW_ROOF_MATERIAL=.292
LIT_PANE,DARK_PANE=.296,.331

# Cedar, sage, slate blue, cream, deep green, and painted timber finishes.
SIDING=((.60,.40,.26),(.50,.58,.47),(.38,.48,.56),(.84,.80,.67),
        (.24,.37,.32),(.72,.73,.67),(.56,.32,.29),(.28,.34,.40),
        (.70,.61,.46),(.48,.52,.52),(.75,.77,.72),(.66,.68,.54))
ROOF=((.25,.27,.27),(.34,.29,.25),(.22,.27,.30),(.36,.35,.32))


# Craftsman, ranch and contemporary. Use the same selection in the distant
# shell and the detailed model. None follows the style's traditional siding.
STYLE_FINISHES=((None,SHAKES,None,BRICK),(None,BRICK,RENDER,None),(None,PANELS,None,SHAKES))
TRIM=(((.85,.83,.74),(.81,.72,.53),(.27,.31,.25)),
      ((.91,.88,.78),(.36,.29,.23),(.74,.76,.72)),
      ((.22,.24,.24),(.34,.33,.29),(.78,.79,.75)))
DOORS=((.25,.16,.09),(.44,.11,.08),(.09,.26,.22),(.08,.16,.24),(.60,.34,.09),(.35,.12,.16))


def compact_house(points,triangles,ground,face,height,seed,tags):
    """One wall quad and at most one roof triangle per surveyed edge."""
    x=sum(a for a,b in points)/len(points)
    z=sum(b for a,b in points)/len(points)
    peak=ground(x,z)+height
    edges=list(zip(points,points[1:]+points[:1]))
    # A hip fan is safe only when the ridge point sees every edge.
    # Fall back to footprint triangulation for re-entrant wings.
    turns=[(a-x)*(d-z)-(b-z)*(c-x) for (a,b),(c,d) in edges]
    hip=tags.get('roof')!='flat' and (min(turns)>0 or max(turns)<0)
    top=peak-min(1.6,height*.23) if hip else peak
    tone=building_styles.wall_color(tags,SIDING[seed%len(SIDING)])
    roof=building_styles.roof_color(tags,ROOF[(seed//47)%len(ROOF)])
    for a,b in edges:
        l,r=((u,min(ground(u,v)-1.,top-.1),v) for u,v in (a,b))
        s,t=(b[0],top,b[1]),(a[0],top,a[1])
        face((l,r,s,l,s,t),tone,.313)
        if hip:face((t,s,(x,peak,z)),roof,ROOF_MATERIAL)
    if not hip:
        for tri in triangles:face([(u,top,v) for u,v in tri],roof,ROOF_MATERIAL)


def house(points,triangles,ground,face,height,seed,tags,detail,entries=None,visit=None,*,distant=False,plan_only=False):
    edges=list(zip(points,points[1:]+points[:1]))
    a,b=max(edges,key=lambda e:math.dist(*e))
    length=math.dist(a,b)
    if length<1:return
    dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
    def across(p):return (p[0]-a[0])*dz-(p[1]-a[1])*dx
    values=list(map(across,points))
    half=(max(values)-min(values))/2
    if half<.15:return
    base=ground(sum(x for x,z in points)/len(points),sum(z for x,z in points)/len(points))
    shape=tags.get('roof','')
    year=str(tags.get('year',''))[:4]
    year=int(year) if year.isdigit() else 0
    # Stable styles for unmapped finishes: Craftsman, postwar ranch and
    # contemporary timber. Surveyed roof shapes take precedence.
    style=(0 if tags.get('home')=='bungalow' or 1890<=year<1945 else
           1 if 1945<=year<=1975 else 2 if year>=1990 else seed%3)
    from pnw import town
    area,era,typical,garden,detached,low=town.local(*a)
    accent=town.accent(*a,tags.get('osm'))
    manufactured=tags.get('use') in building_profile.MANUFACTURED
    if manufactured and not shape:shape='flat'
    if not shape and typical and seed%3:shape=typical
    if not year and tags.get('home')!='bungalow' and area:
        if seed%100<low*70:style=1
        elif seed%100<detached*50:style=0
    if not year and tags.get('home')!='bungalow' and era and seed%4:
        style={'historic':0,'mid':1,'new':2}[era]
    if not year and tags.get('home')!='bungalow' and length/(2*half)>2.1 and height<=8:
        style=1
    if manufactured:style=1
    multi=tags.get('use') in ('apartments','residential','terrace','townhouse')
    if not shape and multi:shape='hipped' if height<10 else 'flat'
    if not shape and style==2 and seed%5==0:shape='skillion'
    levels=building_profile.floors(tags)
    form=RoofForm(points,shape,base+height,height,(.56,.29,.43)[style],
                  minimum_eave=min(height,levels*2.85) if levels else 0.,tags=tags)
    eave=form.eave
    bays=max(1,min(8,int(length/3)))
    entry=length*(bays//2+.5)/bays
    entry_ground=ground(a[0]+dx*entry,a[1]+dz*entry)
    basement=tags.get('basement','no' if manufactured else None)
    below=basement not in ('no','0','none','crawl_space')
    # A raised ranch has its door on the landing between two half flights.
    # Reserve headroom before inferring this layout on wide postwar houses.
    inferred=(style==1 and (not year or 1955<=year<=1985) and
              tags.get('home') not in ('bungalow','cabin','terrace') and seed%5==1)
    split=(below and not multi and length>=9 and eave-entry_ground>=4.25
           and tags.get('split_entry',inferred))
    if split:
        middle=ground(a[0]+dx*length*.5,a[1]+dz*length*.5)
        split=eave-middle>=4.25
        if split:entry,entry_ground=length*.5,middle
    landing=1.32 if split else 0.
    rise=1.78 if split else 1.16 if basement and below else (.65,.40,.55)[style]
    floor=min(entry_ground+rise,max(base,eave-2.45))
    top=form.top
    winding=1 if sum(p[0]*q[1]-p[1]*q[0] for p,q in edges)>0 else -1
    opened=plan=None
    apartments=tags.get('use')=='apartments'
    from pnw.home_interior import STOREY
    stories=min(5,levels or 5) if multi else 1 if split or manufactured else min(3,levels or 2)
    if apartments:stories=min(stories,max(1,1+int((eave-floor-2.42)/STOREY)))
    if entries is not None and eave-floor>=2.42:
        from pnw.home_interior import fit
        lower=below and (split or bool(basement) or any(floor-ground(*p)>1.3 for p in points))
        plan=fit(points,a,b,a[0]+dx*entry,a[1]+dz*entry,winding*dz,-winding*dx,
                 floor,landing,ground,lower and not apartments)
        if plan and apartments:
            from dataclasses import replace
            plan=replace(plan,floors=stories)
        if plan:
            from dataclasses import replace
            from pnw.postal import lot_number
            sides=(entry,length-entry) if winding>0 else (length-entry,entry)
            plan=replace(plan,sides=sides,number=tags.get('number') or lot_number(plan),street=tags.get('street',''),
                         postcode=tags.get('postcode',''))
            entries.append(plan)
            # Match the door even when the survey has refined its elevation.
            if visit and (plan.x,plan.z,plan.nx,plan.nz)==(visit.x,visit.z,visit.nx,visit.nz):
                opened=plan
    if plan_only:return
    palette={'main':(0,6,7,10),'urban':(7,9,10,11),'garden':(1,2,4,8),'courtyard':(0,5,6,9),
             'works':(3,5,7,9)}.get(area,range(len(SIDING)))
    default=building_styles.mapped_color(accent.get('siding')) or SIDING[palette[(seed//7)%len(palette)]]
    material=tags.get('wall_material')
    if material:
        finish=building_styles.CLADDING.get(material)
        if material=='metal':finish=.283
        if material=='glass':finish=DARK_PANE
    else:
        finish=STYLE_FINISHES[style][(seed//31)%4]
        if finish==BRICK and not accent.get('siding'):
            default=building_styles.PALETTES['merchant'][(seed//11)%4]
    siding=building_styles.wall_color(tags,default)
    roof=building_styles.roof_color(tags,ROOF[(seed//47)%len(ROOF)])
    trim=building_styles.mapped_color(accent.get('trim')) or TRIM[style][(seed//53)%3]
    door=DOORS[(seed//17)%len(DOORS)]
    foundation=BRICK if split else ASHLAR if style==0 else PANELS
    masonry=(.46,.29,.22) if split else (.50,.49,.45)
    shell=edges
    if opened:
        from pnw.home_interior import DOOR
        left,right=((a[0]+dx*t,a[1]+dz*t) for t in (entry-DOOR,entry+DOOR))
        shell=[(a,left),(right,b)]+[edge for edge in edges if edge!=(a,b)]
        low=floor-landing+2.18
        l=(left[0],low,left[1]);r=(right[0],low,right[1])
        hi=(right[0],top(right),right[1]);end=(left[0],top(left),left[1])
        face((l,r,hi,l,hi,end),siding,finish or .284)
        opened.render(face,seed)
    foundation_edges=shell
    if opened and opened.rear:
        # Only the foundation is pierced. The main storey's wall continues
        # above the rear door, including its siding and upstairs windows.
        p,q=opened.rear
        left,right=sorted((opened.point(u,opened.depth) for u in (-DOOR,DOOR)),
                          key=lambda pt:math.dist(pt,p))
        foundation_edges=[edge for edge in shell if edge!=opened.rear]+[(p,left),(right,q)]
        from pnw.home_interior import STOREY
        for u,h,k,tone in ((DOOR,floor-STOREY+2.16,floor,masonry),(.78,floor-STOREY+2.15,floor-STOREY+2.25,trim)):
            l,r=opened.point(-u,opened.depth+.03),opened.point(u,opened.depth+.03)
            v=(l[0],h,l[1]),(r[0],h,r[1]),(r[0],k,r[1]),(l[0],k,l[1])
            face((v[0],v[1],v[2],v[0],v[2],v[3]),tone,0.)
    for p,q in foundation_edges:
        lo=(p[0],min(floor,ground(*p)-1),p[1]);ro=(q[0],min(floor,ground(*q)-1),q[1])
        lt=(p[0],floor,p[1]);rt=(q[0],floor,q[1])
        face((lo,ro,rt,lo,rt,lt),masonry,foundation)
    for l,r in shell:
        cladding=finish or .284
        if style==2 and not finish:cladding=.285 if abs(r[0]-l[0])>=abs(r[1]-l[1]) else .286
        chain=form.edge(l,r)
        for p,q in zip(chain,chain[1:]):
            lo=(p[0],floor,p[1]);ro=(q[0],floor,q[1])
            lt=(p[0],top(p),p[1]);rt=(q[0],top(q),q[1])
            vertices=(lo,ro,rt,lo,rt,lt)
            if distant and not plan and math.dist(l,r)>=3. and max(lt[1],rt[1])<=eave+.01:
                # Encode distant bays in the wall itself. Keep the original
                # cladding on gables, with no extra panes or draw calls.
                glass=building_styles.GLAZED.get(cladding,.313)
                face(vertices,siding,building_styles.window_levels(glass,floor,eave,vertices,stories))
            else:face(vertices,siding,cladding)
    form.surface(triangles,face,roof,ROOF_MATERIAL)
    if not detail and not plan:return
    # Some households are asleep. A visit turns the hall light on.
    awake=bool(opened or (seed//11)%4!=0)
    for p,q in edges:
        span=math.dist(p,q)
        if span<3.:continue
        ux,uz=(q[0]-p[0])/span,(q[1]-p[1])/span
        def panel(left,right,bottom,upper,depth,color,material=0.):
            vertices=[]
            for t,h in ((left,bottom),(right,bottom),(right,upper),(left,upper)):
                x,z=p[0]+t*ux,p[1]+t*uz
                vertices.append((x+winding*uz*depth,floor+h,z-winding*ux*depth))
            l,r,s,t=vertices
            face((l,r,s,l,s,t),color,material)
        if not detail:
            # Only a few panes survive at flight distance. Keep their actual
            # bay and light state as the full facade replaces this shell.
            count=max(1,min(8,int(span/3)))
            if p==a and split and count%2==0:count-=1
            if p==a:
                panel(entry-.66,entry+.66,-landing,2.18-landing,.055,door)
                panel(entry-.4,entry+.4,1.30-landing,1.95-landing,.11,(.32,.43,.47),LIT_PANE if awake else DARK_PANE)
            for i in (range(count) if multi and count<=5 else sorted({0,count-1})):
                c=span*(i+.5)/count
                if multi:
                    for story in range(1,stories):
                        sill=.71+story*STOREY if apartments else 3.35+3*(story-1)
                        if floor+sill+1.1>eave:break
                        pane=LIT_PANE if awake and (seed+i*7+story)%5<2 else DARK_PANE
                        panel(c-.62,c+.62,sill+.11,sill+1.16,.11,(.26,.37,.41),pane)
                if p==a and (i==count//2 or multi and count>4 and i in (0,count-1)):continue
                if ground(p[0]+c*ux,p[1]+c*uz)>floor+.41:continue
                pane=LIT_PANE if awake and (seed+3*i)%5<2 else DARK_PANE
                panel(c-.68,c+.68,.82,1.99,.11,(.26,.37,.41),pane)
            continue
        # Trim follows the wall under each eave, even on sloping streets.
        if abs(across(p)-across(q))<.12:
            band=[]
            for t,h in ((0.,-.16),(span,-.16),(span,0.),(0.,0.)):
                x,z=p[0]+t*ux,p[1]+t*uz
                band.append((x+winding*uz*.09,top((x,z))+h,z-winding*ux*.09))
            l,r,s,t=band
            face((l,r,s,l,s,t),trim,0.)
        if split:
            if p==a:
                panel(0.,entry-.77,-.09,.06,.04,trim)
                panel(entry+.77,span,-.09,.06,.04,trim)
            else:panel(0.,span,-.09,.06,.04,trim)
        bays=max(1,min(8,int(span/3)))
        if p==a and split and bays%2==0:bays-=1
        def grade(x,z,radius):
            return max(ground(x+t*ux,z+t*uz) for t in (-radius,0.,radius))-floor
        for i in range(bays):
            center=span*(i+.5)/bays
            x,z=p[0]+center*ux,p[1]+center*uz
            entrance=p==a and (i==bays//2 or multi and bays>4 and i in (0,bays-1))
            # Let the site expose only the top of the lower floor uphill.
            # Downhill it can have full daylight glazing at a fixed sill.
            over_exit=(opened and opened.rear==(p,q) and abs(opened.local(x,z)[0])<1.67)
            if not entrance and not over_exit:
                span_below=.86 if split else .62
                terrain=grade(x,z,span_below)
                sill=max(-1.78,terrain+.24)
                if below and sill<=-.72:
                    panel(center-span_below,center+span_below,sill,-.28,.055,trim)
                    panel(center-span_below+.09,center+span_below-.09,sill+.08,-.36,
                          .08,(.24,.31,.33),LIT_PANE if awake and split and (seed+i)%4==0 else DARK_PANE)
                    panel(center-.04,center+.04,sill+.08,-.36,.10,trim)
                elif terrain<-.50 and basement not in ('no','0','none'):
                    panel(center-.26,center+.26,-.33,-.17,.04,(.25,.27,.25))
            for story in range(1,stories):
                sill=.71+story*STOREY if apartments else 3.35+3*(story-1)
                # Fit under both corners of a sloping roof, including low half-stories.
                lintel=min(top((x+t*ux,z+t*uz)) for t in (-.72,.72))-floor-.24
                head=min(sill+1.27,lintel)
                if head-sill<.76:break
                if sill<grade(x,z,.72)+.2:continue
                panel(center-.72,center+.72,sill,head,.05,trim)
                lit=LIT_PANE if awake and (seed+i*7+story)%5<2 else DARK_PANE
                panel(center-.62,center+.62,sill+.11,head-.11,.08,(.26,.37,.41),lit)
                if multi and i%2==0:
                    panel(center-.95,center+.95,sill-.25,sill-.08,.5,trim)
                    for offset in (.12,.46):
                        panel(center-.95,center+.95,sill+offset,sill+offset+.05,.5,trim)
            if entrance:
                def entry_panel(left,right,bottom,upper,depth,color,material=0.):
                    panel(left,right,bottom-landing,upper-landing,depth,color,material)
                if split:
                    panel(center-.61,center+.61,1.78,2.31,.06,trim)
                    panel(center-.52,center+.52,1.86,2.23,.09,(.32,.43,.47),DARK_PANE)
                for side in (-.72,.72):
                    entry_panel(center+side-.06,center+side+.06,0,2.28,.08,trim)
                entry_panel(center-.78,center+.78,2.18,2.28,.08,trim)
                # A small covered stoop gives timber houses a sheltered entrance.
                # Keep the porch and posts within the width of their host wall.
                outer=.95 if span<6 else 1.35
                outer=min(outer*(1.30 if style==0 else 1.)*(1+.25*detached),center-.2,span-center-.2)
                for side in (-outer,outer):
                    entry_panel(center+side-.06,center+side+.06,0,2.3,.9,trim)
                def canopy(t,depth,h):
                    x,z=p[0]+t*ux,p[1]+t*uz
                    return x+winding*uz*depth,floor-landing+h,z-winding*ux*depth
                # Swing the glazed leaf out over the stoop, clear of both runs.
                def leaf(left,right,bottom,upper,offset,color,material=0.):
                    if not opened:
                        entry_panel(center+left,center+right,bottom,upper,.08+offset,color,material)
                        return
                    def swung(u,h):
                        return canopy(center-.66-.866*(u+.66),.08+.5*(u+.66)+offset,h)
                    l,r,s,t=swung(left,bottom),swung(right,bottom),swung(right,upper),swung(left,upper)
                    face((l,r,s,l,s,t),color,material)
                leaf(-.66,.66,0,2.18,0.,door)
                leaf(-.4,.4,1.30,1.95,.02,(.32,.43,.47),LIT_PANE if awake else DARK_PANE)
                leaf(.43,.49,.91,1.02,.04,(.83,.64,.33))
                if plan:
                    from pnw.postal import mail_slot
                    if mail_slot(plan):
                        leaf(-.215,.215,.79,.89,.028,(.77,.57,.27))
                        leaf(-.18,.18,.835,.868,.034,(.11,.09,.075))
                drop=max(0.,floor-landing-ground(x+winding*uz,z-winding*ux))
                steps=min(9,math.ceil(drop/.18))
                for step in range(steps):
                    near=0. if step==0 else 1.+(step-1)*.26
                    far=1.+step*.26
                    y=-step*drop/steps
                    for u in (-outer,outer):
                        corners=[canopy(center+u,d,h) for d,h in
                                 ((near,y),(far,y),(far,-drop-.15),(near,-drop-.15))]
                        l,r,s,t=corners
                        face((l,r,s,l,s,t),(.43,.42,.38),foundation)
                    for coords in (((-outer,near,y),(outer,near,y),(outer,far,y),(-outer,far,y)),
                                   ((-outer,far,y),(outer,far,y),(outer,far,y-drop/steps),(-outer,far,y-drop/steps))):
                        l,r,s,t=[canopy(u+center,d,h) for u,d,h in coords]
                        face((l,r,s,l,s,t),(.53,.51,.46),0.)
                if manufactured:
                    # A shallow metal porch awning below the low eave.
                    l,r,s,t=(canopy(center+u,d,h) for u,d,h in
                             ((-outer-.14,.02,2.43),(outer+.14,.02,2.43),
                              (outer+.14,1.1,2.32),(-outer-.14,1.1,2.32)))
                    face((l,r,s,l,s,t),roof,ROOF_MATERIAL)
                    entry_panel(center-outer-.14,center+outer+.14,2.23,2.32,1.10,trim)
                    continue
                for side in (-outer-.14,outer+.14):
                    l=canopy(center+side,.02,2.32);r=canopy(center+side,1.08,2.32)
                    m=canopy(center,.02,2.90);n=canopy(center,1.08,2.90)
                    face((l,r,n,l,n,m),roof,ROOF_MATERIAL)
                    # Fascia and tie beam outline the porch against matching siding.
                    low=canopy(center+side,1.10,2.21)
                    high=canopy(center,1.10,2.79)
                    face((r,n,high,r,high,low),trim,0.)
                entry_panel(center-outer-.14,center+outer+.14,2.21,2.32,1.10,trim)
                face((canopy(center-outer-.14,1.08,2.32),canopy(center+outer+.14,1.08,2.32),
                      canopy(center,1.08,2.90)),siding,finish or .284)
            else:
                # Tall divided lights, wide picture windows, or a lower sill.
                width,sill,head=((.68,.82,2.12),(.99,.98,1.98),(.84,.61,2.13))[style]
                width=min(width,span/bays*.5-.17)
                if sill-.16<grade(x,z,width+.09)+.16:continue
                panel(center-width-.09,center+width+.09,sill-.09,head+.09,.05,trim)
                pane=LIT_PANE if awake and (seed+3*i)%5<2 else DARK_PANE
                panel(center-width,center+width,sill,head,.08,(.26,.37,.41),pane)
                if style==0:panel(center-width,center+width,head-.37,head-.31,.10,trim)
                else:
                    bar=center+width*(.42 if style==1 else -.34)
                    panel(bar-.035,bar+.035,sill,head,.10,trim)
                if span/bays>2.05 and style==0:
                    for sign in (-1,1):
                        at=center+sign*.85
                        panel(at-.11,at+.11,sill-.06,head+.06,.12,door)
                elif (style==1 and seed%2) or (seed+17*i)%100<65*garden or accent.get('planters'):
                    panel(center-width-.08,center+width+.08,sill-.16,sill,.23,(.44,.24,.14))
                    panel(center-width,center+width,sill,sill+.10,.21,(.35,.47,.19))
    return opened


def front_yard(points,seed,ground,face,blocked,site):
    """Use the same facade and winding as the porch. Leave the steps open."""
    from pnw.habitats import draw_ground_plant
    edges=list(zip(points,points[1:]+points[:1]))
    a,b=max(edges,key=lambda edge:math.dist(*edge))
    length=math.dist(a,b)
    if length<8:return
    winding=1 if sum(p[0]*q[1]-p[1]*q[0] for p,q in edges)>0 else -1
    dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
    for side in (-1,1):
        offset=length*.5+side*min(5.,length*.34)
        for n in range(2):
            t=offset+side*n*1.1
            x,z=a[0]+t*dx+2.7*dz*winding,a[1]+t*dz-2.7*dx*winding
            if not blocked(x,z,1.2):
                # Clusters of low evergreen foliage and a contrasting flower
                # border. Test the whole bed against the same road exclusion.
                flowers=n and seed%3
                draw_ground_plant(x,ground(x,z),z,site,30 if flowers else 20,seed*4+side*4,face)
                if not n and seed%4:
                    for j in (-1,1):
                        u,v=x+.68*j*dz*winding,z-.68*j*dx*winding
                        h=ground(u,v)
                        if abs(h-ground(x,z))<.36 and not blocked(u,v,.58):
                            draw_ground_plant(u,h,v,site,30 if j==1 else 20,seed+13*j,face)
