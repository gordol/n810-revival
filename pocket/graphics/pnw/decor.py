"""Room finishes. Existing surface and inventory indices are permanent save IDs."""
from dataclasses import replace

ROOM_NAMES=('Living area','Bedroom','Bathroom')
PAPER=(('Midnight vine',82),('Meadow bloom',76),('Fern mist',69),
       ('Marsh flight',98),('Gilded fan',92),('Hollyhocks',88))
PAINT=(('Rain shadow',35),('Tidepool',42),('Terra cotta',38),('Berry wine',43),('Soft linen',32),
       ('Ink blue',46),('Deep plum',48),('Oxheart crimson',48))
FLOOR=(('Harbor check',110),('Fired rosette',160),('Honey oak',140))
AISLES={'Paint':PAINT,'Wallpaper':PAPER,'Tile & flooring':FLOOR}
HARDWARE=('Paint','Wallpaper','Tile & flooring','Home & garden')
# Stock is serialized by position, independently of department display order.
STOCK=PAINT[:5]+PAPER[:3]+FLOOR+PAPER[3:]+PAINT[5:]
COLORS=((.48,.58,.60),(.11,.31,.32),(.71,.37,.26),(.44,.17,.25),(.88,.81,.67),
        (.085,.15,.19),(.225,.095,.205),(.345,.065,.115))
FEATURES=('fireplace','headboard','vanity')
# IDs 12–15 remain invalid in legacy lots. Material IDs 4–8 are floors and brick.
FULL=(1,2,3,16,17,18)
ACCENTS=(9,10,11,19,20,21)
PAINT_IDS=(4,5,6,7,8,22,23,24)
PRINTS=(1,2,3,9,10,11)
WALLS={**dict(zip(ACCENTS,PAPER)),**dict(zip(FULL,PAPER)),**dict(zip(PAINT_IDS,PAINT))}
SURFACES={'Walls':WALLS,'Ceiling':dict(enumerate(PAPER,1)),'Floor':dict(enumerate(FLOOR,1))}
LABOR={'Walls':95,'Ceiling':125,'Floor':185}


def room_finishes(key,room):
    # Keep the original eight bits in place. A second byte per room carries
    # the high wall and ceiling bits and the paint behind an accent.
    low=(key>>(40+room*8))&255
    high=(key>>(64+room*8))&255
    return (low&15)|((high&1)<<4), ((low>>4)&3)|((high&2)<<1), low>>6, high>>2


def valid_finishes(key):
    for room in range(len(ROOM_NAMES)):
        wall,ceiling,_,paint=room_finishes(key,room)
        if wall and wall not in WALLS or ceiling>len(PAPER):return False
        if paint and (wall not in ACCENTS or paint>len(PAINT)):return False
    return True


def chosen(lot,room,surface):
    wall,ceiling,floor,_=room_finishes(lot.key,room)
    return {'Walls':wall,'Ceiling':ceiling,'Floor':floor}[surface]


def background(lot,room):
    wall,_,_,paint=room_finishes(lot.key,room)
    if wall in PAINT_IDS:return wall
    return PAINT_IDS[paint-1] if paint else 0


def needs_kit(lot,room,surface,index):
    if not index:return False
    # Stripping back an existing installation leaves its feature wall intact.
    return not (surface=='Walls' and index in ACCENTS and chosen(lot,room,surface)==FULL[ACCENTS.index(index)])


def preview(lot,room,surface,index):
    wall,ceiling,floor,paint=room_finishes(lot.key,room)
    if surface=='Ceiling':ceiling=index
    elif surface=='Floor':floor=index
    elif surface=='Walls':
        base=background(lot,room)
        if index in PAINT_IDS and wall in ACCENTS:
            paint=PAINT_IDS.index(index)+1
        else:
            paint=PAINT_IDS.index(base)+1 if index in ACCENTS and base else 0
            wall=base if not index and wall in ACCENTS else index
    else:raise ValueError('Unknown surface')
    low=(wall&15)|((ceiling&3)<<4)|(floor<<6)
    high=(wall>>4)|((ceiling>>2)<<1)|(paint<<2)
    shift=40+8*room
    return replace(lot,key=(lot.key&~(0xff0000ff<<shift))|((low|(high<<24))<<shift))


def install(view,lot,room,surface,index,hire):
    from pnw.domestic import INDEX
    from pnw.world_edits import ROOMS,inside
    if (not view.on_city_foot() or inside(view.career.edits,*view.camera[:2])!=lot or
            (room and not lot.key&ROOMS)):return 'Return to the room first'
    fee=LABOR[surface]
    updated=preview(lot,room,surface,index)
    if lot==updated:return 'Already installed'
    cost=fee if hire and not view.career.open_mode else 0
    if view.wallet<cost:return f'Need ${cost} for labor'
    if needs_kit(lot,room,surface,index) and not view.career.open_mode:
        product=INDEX[SURFACES[surface][index][0]]
        if not view.career.household.stock[product]:return 'Buy materials at a hardware store'
        view.career.household.stock[product]-=1
    items=view.career.edits
    items[items.index(lot)]=updated
    view.wallet-=cost
    view.career.edition+=1
    view.career.save(view)
    return f'{ROOM_NAMES[room]} · {surface.lower()} finished'


def surfaces(lot,point,quad,divided):
    # Coordinates on each face are in local metres. Adjacent wall sections
    # share a repeat, including across the lintel and sill of a window.
    def wall(room,l,r,b,t,d,side=False,feature=False):
        def p(a,y):return point(d,a,y) if side else point(a,d,y)
        style=chosen(lot,room,'Walls')
        if style in ACCENTS:
            style=FULL[ACCENTS.index(style)] if feature else background(lot,room)
        if style in PAINT_IDS:quad(p(l,b),p(r,b),p(r,t),p(l,t),COLORS[PAINT_IDS.index(style)])
        elif style:quad(p(l,b),p(r,b),p(r,t),p(l,t),(PRINTS[FULL.index(style)],int(side),0),.299)
    def plane(room,l,r,a,b):
        for surface,height in (('Floor',.413),('Ceiling',3.43)):
            style=chosen(lot,room,surface)
            if not style:continue
            if room==2 and surface=='Floor':height=.441
            material=style+3 if surface=='Floor' else PRINTS[style-1]
            quad(point(l,a,height),point(r,a,height),point(r,b,height),point(l,b,height),(material,2,0),.299)
    if not divided:
        plane(0,-3.83,3.83,-2.84,2.84)
        return wall
    plane(0,-3.83,3.83,-.12,2.84)
    plane(0,-1.24,1.24,-2.84,-.12)
    for sign,room in ((-1,1),(1,2)):
        l,r=sorted((1.24*sign,3.83*sign))
        plane(room,l,r,-2.84,-.12)
        wall(0,l,r,.43,3.43,-.048)
        wall(room,l,r,.43,3.43,-.19,feature=room==2)
        for face,zone in ((1.31,room),(1.17,0)):
            for a,b,h in ((-2.84,-2.25,.43),(-.70,-.19,.43),(-2.25,-.70,2.68)):
                wall(zone,a,b,h,3.43,sign*face,True)
    return wall


def fireplace(box,point,quad,lit):
    # The opening is empty between the two jambs. The fire sits behind
    # their front edges, with a firebrick back and a stone hearth below it.
    x=2.57
    stone=(.32,.32,.31)
    brick=(7,0,0)
    box(x,2.31,.41,2.03,1.01,.19,stone)
    box(x,2.51,1.6,1.9,.66,.34,stone)
    box(x,2.81,.59,1.38,.04,1.02,(.115,.078,.058))
    for side in (-1,1):
        box(x+side*.82,2.51,.58,.26,.66,1.04,stone)
        a,b=x+side*.69,x+side*.95
        quad(point(a,2.17,.6),point(b,2.17,.6),point(b,2.17,1.6),point(a,2.17,1.6),brick,.299)
        c=x+side*.68
        quad(point(c,2.17,.6),point(c,2.78,.6),point(c,2.78,1.6),point(c,2.17,1.6),(7,1,0),.299)
    quad(point(x-.95,2.17,1.6),point(x+.95,2.17,1.6),point(x+.95,2.17,1.94),point(x-.95,2.17,1.94),brick,.299)
    quad(point(x-.69,2.78,.6),point(x+.69,2.78,.6),point(x+.69,2.78,1.6),point(x-.69,2.78,1.6),(8,0,0),.299)
    for j in range(5):box(x+(j-2)*.23,2.47,.61,.039,.5,.085,(.10,.09,.08))
    if lit:
        quad(point(1.97,2.32,.76),point(3.17,2.32,.76),point(3.17,2.32,1.57),point(1.97,2.32,1.57),(.9,.5,.1),.297)
