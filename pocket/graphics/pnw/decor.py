"""One byte per room in the existing lot record. Choices are permanent save IDs."""
from dataclasses import replace

ROOM_NAMES=('Living area','Bedroom','Bathroom')
PAPER=(('Midnight vine',82),('Meadow bloom',76),('Fern mist',69))
PAINT=(('Rain shadow',35),('Tidepool',42),('Terra cotta',38),('Berry wine',43),('Soft linen',32))
FLOOR=(('Harbor check',110),('Fired rosette',160),('Honey oak',140))
AISLES={'Paint':PAINT,'Wallpaper':PAPER,'Tile & flooring':FLOOR}
HARDWARE=('Paint','Wallpaper','Tile & flooring','Home & garden')
COLORS=((.48,.58,.60),(.11,.31,.32),(.71,.37,.26),(.44,.17,.25),(.88,.81,.67))
# Wall IDs 1–8 keep existing saves. IDs 9–11 reuse the same rolls on one wall.
ACCENT=8
FEATURES=('fireplace','headboard','vanity')
WALLS=PAPER+PAINT+PAPER
SURFACES={'Walls':(0,15,WALLS,95),'Ceiling':(4,3,PAPER,125),'Floor':(6,3,FLOOR,185)}


def chosen(lot,room,surface):
    shift,mask,_,_=SURFACES[surface]
    return (lot.key>>(40+room*8+shift))&mask


def needs_kit(lot,room,surface,index):
    if not index:return False
    # Stripping back an existing installation leaves its feature wall intact.
    return not (surface=='Walls' and index>ACCENT and chosen(lot,room,surface)==index-ACCENT)


def preview(lot,room,surface,index):
    offset,mask,_,_=SURFACES[surface]
    shift=40+8*room+offset
    return replace(lot,key=(lot.key&~(mask<<shift))|(index<<shift))


def install(view,lot,room,surface,index,hire):
    from pnw.domestic import INDEX
    from pnw.world_edits import ROOMS,inside
    if (not view.on_city_foot() or inside(view.career.edits,*view.camera[:2])!=lot or
            (room and not lot.key&ROOMS)):return 'Return to the room first'
    _,_,goods,fee=SURFACES[surface]
    if chosen(lot,room,surface)==index:return 'Already installed'
    cost=fee if hire and not view.career.open_mode else 0
    if view.wallet<cost:return f'Need ${cost} for labor'
    if needs_kit(lot,room,surface,index) and not view.career.open_mode:
        product=INDEX[goods[index-1][0]]
        if not view.career.household.stock[product]:return 'Buy materials at a hardware store'
        view.career.household.stock[product]-=1
    updated=preview(lot,room,surface,index)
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
        if style>ACCENT:
            if not feature:return
            style-=ACCENT
        if style>3:quad(p(l,b),p(r,b),p(r,t),p(l,t),COLORS[style-4])
        elif style:quad(p(l,b),p(r,b),p(r,t),p(l,t),(style,int(side),0),.299)
    def plane(room,l,r,a,b):
        for surface,height,offset in (('Floor',.413,3),('Ceiling',3.43,0)):
            style=chosen(lot,room,surface)
            if not style:continue
            if room==2 and surface=='Floor':height=.441
            quad(point(l,a,height),point(r,a,height),point(r,b,height),point(l,b,height),(style+offset,2,0),.299)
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
