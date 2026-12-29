"""Interior fittings. The same fixture centers are used for work and interaction."""
from pnw.shop_floor import fixtures
from pnw.workrooms import fixtures as locations, SECTIONS,BINS,DRAWER,BOXES
from pnw import branch_layout as layout

OAK=(.39,.23,.15)
DARK=(.092,.125,.15)
BRASS=(.81,.62,.33)
JADE=(.08,.29,.29)
STEEL=(.42,.49,.52)
CREAM=(.92,.87,.73)
NAVY=(.078,.16,.29)
RED=(.71,.17,.11)


def render(room,panel):
    box,text=fixtures(panel)
    w=room.width
    sites=locations(room)
    def sign(title,u,d,h,width,color=JADE,height=.34):
        box(u,d,h,width,.04,height,color)
        text(title,u,d-.024,h+height*.22,width*.90,height*.56,CREAM)
    def strip(u,d,h,width):
        box(u,d,h,width,.12,.042,(1.,.85,.57),.293)
    def plinth(u,d,w,l,h,tone):
        box(u,d,.03,w-.13,l-.1,.11,DARK)
        box(u,d,.14,w-.06,l-.05,h-.18,tone)
        box(u,d,h-.04,w,l,.04,CREAM)
    def back(title,u,d,h,width,color=JADE,height=.31):
        # Rotate the complete sign including its lettering toward staff.
        box(u,d,h,width,.04,height,color)
        _,write=fixtures(lambda pts,c,m:panel([(-x,y,-z) for x,y,z in pts],c,m))
        write(title,-u,-d-.024,h+height*.22,width*.90,height*.56,CREAM)

    end=room.depth
    for side in (-1,1):
        for j in range(1 if end<7 else 3):
            strip(side*w*.52,end*(j+.5)/(1 if end<7 else 3),3.2,w*.68)
        box(side*(w-.055),end/2,0,.1,end,.18,OAK)
    if room.kind=='bank' or (room.kind=='post_office' and end>=9):
        mid,d,half,r=layout.desk(room)
        bank=room.kind=='bank'
        tone=JADE if bank else NAVY
        plinth(mid,d,half*2,2*r,1.02,OAK if bank else STEEL)
        box(mid,d-r,.23,half*2-.08,.04,.62,tone)
        box(mid,d-r,.87,half*2-.08,.03,.036,BRASS if bank else RED)
        sign('STAFF',layout.passage(room),d,2.34,1.12,tone,.27)
        for side in (-1,1):box(layout.passage(room)+side*.44,d,2.60,.02,.02,.68,DARK)
        if bank:
            box(0,end-.07,.03,w*2,.08,3.2,JADE)
            for side in (-1,1):
                for j in range(int((w-1.46)/.13)):
                    box(side*(w-.11-j*.13),end-.17,.03,.067,.12,3.17,OAK)
                box(1.44*side,end-.18,.06,.023,.10,3.11,BRASS)
            sign('MEMBER SERVICES',0,end-.21,2.36,2.7,JADE,.38)
            strip(0,end-.22,2.25,2.48)
            for j in range(int(half*13)):
                box(mid-half+.11+.15*j,d-r-.04,.14,.04,.06,.71,OAK)
            for key in DRAWER:
                u,_=sites[key]
                box(u,d,1.02,.54,.42,.022,DARK)
                if key.isdigit():
                    box(u,d,1.043,.30,.21,.058,(.37,.52,.38))
                    box(u,d,1.101,.08,.215,.004,BRASS)
                title=key if key.isdigit() else 'PAY' if key=='Pay client' else 'UNDO'
                back(title,u,d+r,.77,.49,DARK,.17)
            if end>=7:
                for i in range(3):
                    box(-w+.5,1.08+i*.91,.13,.77,.84,.34,JADE)
                    box(-w+.18,1.08+i*.91,.44,.16,.84,.54,JADE)
                computer(box,mid+1.85,d,1.02,True)
                sign('TELLER',mid-1.14,d-r-.11,.40,1.25,JADE,.26)
            return
        # A window clerk keeps serving people while sorters work in back.
        computer(box,mid-.43,d,1.02,True)
        sign('POSTAGE',mid-1.36,d-r-.035,.39,1.37,NAVY,.27)
        for key,(u,v) in zip(BOXES,layout.bays(room)):
            box(u,v,1.02,.85,.72,1.1,NAVY)
            for h in (1.06,1.39,1.72):
                box(u,v-.37,h,.80,.045,.31,STEEL)
                box(u+.30,v-.41,h+.11,.085,.06,.09,DARK)
                box(u,v+.36,h,.75,.04,.27,DARK)
                box(u,v+.42,h,.75,.19,.025,STEEL)
            sign(key,u,v-.41,1.42,.44,NAVY,.23)
            back(key,u,v+.43,1.05,.62,RED,.19)
    if room.kind=='library' and end>=9:
        reading_room(room,panel,box,sign)
    # A side rack of periodicals or mailing supplies for walk-in visitors.
    side=1 if room.kind=='library' else -1
    for row in range(3):
        h=.70+row*.32
        box(side*(w-.12),1.17,h,.21,1.16,.046,OAK)
        for i in range(4):
            box(side*(w-.13),.75+.28*i,h+.046,.09,.23,.25,(JADE,CREAM,RED,NAVY)[(i+row)%4])
            box(side*(w-.18),.75+.28*i,h+.18,.012,.15,.038,BRASS)
    if room.kind=='library':
        # Three oak stacks, bookends and a two-level return trolley near the door.
        palette=(JADE,RED,CREAM,NAVY,(.55,.31,.14),(.41,.20,.25),(.24,.37,.25))
        for j,key in enumerate(SECTIONS if end<9 else ()):
            u,d=sites[key]
            span=w*.60
            box(u,d+.19,.04,span,.35,2.66,OAK)
            for k in range(5):
                h=.22+k*.445
                box(u,d-.08,h,span,.40,.045,(.57,.37,.21))
                for i in range(int((span-.1)/.106)):
                    q=(i*17+k*7+j*31)%23
                    if q==4:continue
                    a=u-span/2+.1+.106*i
                    box(a,d-.08,h+.045,.098,.31,.26+.014*(q%9),palette[(q+j+k)%7])
                    box(a,d-.238,h+.09,.061,.012,.052,CREAM)
            sign(key,u,d-.16,2.51,span-.04)
            strip(u,d-.15,2.43,span-.06)
        u,d=sites['Returns']
        for side in (-1,1):
            for end in (-1,1):
                box(u+side*.33,d+end*.3,.05,.04,.04,1.08,JADE)
        for h in (.28,.95):box(u,d,h,.72,.68,.04,OAK)
        sign('RETURNS',u,d-.31,.6,.73,JADE,.19)
        for i in range(4):box(u,d,.32+i*.057,.41,.27,.055,palette[i])
        return
    box(0,end-.07,0,2*w,.08,3.22,NAVY)
    sign('PARCEL DISPATCH',0,end-.21,2.59,2*w-.6,NAVY,.46)
    box(0,end-.19,2.49,2*w,.08,.058,RED)
    for k,key in enumerate(BINS):
        u,d=sites[key]
        span=w*(.45 if end>=9 else .52)
        box(u,d+.12,.08,span,.42,2.15,STEEL)
        box(u,d-.12,.96,span-.12,.11,.67,DARK)
        for side in (-1,1):box(u+side*(span/2-.05),d-.12,.08,.08,.25,2.15,NAVY)
        sign(key.upper(),u,d-.18,1.76,span-.14,(JADE,NAVY,RED)[k])
        box(u,d-.25,.93,span-.08,.34,.04,CREAM)
        for n in range(3):
            box(u,d-.1,.18+n*.23,span-.18,.1,.19,(.32,.39,.45))
            box(u,d-.17,.26+n*.23,.19,.06,.04,DARK)
    u,d=sites['Scale']
    plinth(u,d,.91,.92,.91,NAVY)
    box(u,d,.91,.68,.66,.19,DARK)
    box(u,d,1.10,.75,.7,.045,STEEL)
    sign('SCALE',u,d-.49,.51,.81,NAVY,.22)
    box(u-.346,d,.95,.014,.3,.1,(.18,.66,.51),.293)


def computer(box,u,d,h,reverse=False):
    front=1 if reverse else -1
    box(u,d,h,.36,.24,.04,DARK)
    box(u,d,h+.04,.095,.08,.28,STEEL)
    box(u,d,h+.15,.68,.07,.42,DARK)
    box(u,d+front*.04,h+.18,.62,.018,.36,(.15,.32,.37),.293)
    for j in range(4):
        box(u-.07,d+front*.053,h+.24+j*.065,.36+.04*(j%2),.01,.025,CREAM)
    box(u,d+front*.28,h,.41,.13,.025,DARK)
    for j in range(3):box(u,d+front*(.24+j*.04),h+.025,.37,.016,.005,STEEL)
    box(u+.30,d+front*.26,h,.065,.10,.03,DARK)


def reception(room,panel):
    box,text=fixtures(panel)
    u,d,r,half=next(layout.blocks(room))
    box(u,d,.02,r*2-.18,half*2-.12,.14,DARK)
    box(u,d,.16,r*2-.10,half*2-.08,.81,OAK)
    box(u,d,.97,r*2,half*2,.08,CREAM)
    computer(box,-.53,d,1.05,True)
    box(.42,d-.21,1.05,.19,.20,.075,DARK)
    box(.42,d-.23,1.125,.15,.08,.008,JADE,.293)
    box(u,d-half,.37,r*1.62,.04,.37,JADE)
    label={'cinema':'TICKETS','gallery':'VISITORS','museum':'VISITORS','dmv':'LICENSING'}
    text(label.get(room.kind,'CHECKOUT'),u,d-half-.024,.465,r*1.4,.18,CREAM)


def reading_room(room,panel,box,sign):
    # Thin spine and label faces on continuous backing keep long, double-sided
    # ranges affordable. Reserve geometry for the ends and adjustable shelves.
    palette=(JADE,RED,CREAM,NAVY,(.60,.39,.14),(.36,.18,.25),(.27,.39,.24))
    w=room.width
    def spine(x,y,z,left,right,c):
        panel(((x,y,left),(x,y,right),(x,z,right),(x,z,left)),c)
    for j,(u,d,r,length) in enumerate(layout.stacks(room)):
        box(u,d,.06,.58,2*length,1.94,OAK)
        for side in (-1,1):
            box(u,d+side*length,.04,.70,.09,2.,OAK)
        sign(SECTIONS[j],u,d-length-.08,1.47,.70,JADE,.23)
        for k in range(5):
            h=.13+k*.37
            box(u,d,h,.70,2*length,.038,(.52,.33,.17))
            for side in (-1,1):
                a=d-length+.05
                i=0
                while a<d+length-.13:
                    q=(i*17+k*7+j*31+side*3)%23
                    span=.066+.009*(q%6)
                    x=u+side*(.303+.004*(q%7))
                    top=h+.27+.012*(q%8)
                    spine(x,h+.038,top,a,a+span,palette[(q+j+k)%7])
                    spine(x+.003*side,h+.07,h+.11,a+.012,a+span-.01,CREAM)
                    a+=span+.006
                    i+=1
        box(u,d,1.985,.75,2*length+.09,.068,OAK)
    def chair(u,d,side):
        for a in (-.22,.22):
            for b in (-.21,.21):box(u+a,d+b,.03,.05,.05,.41,OAK)
        box(u,d,.44,.52,.50,.065,JADE)
        box(u,d+side*.246,.50,.52,.065,.44,JADE)
    def table(u,d,width,length):
        for a in (-1,1):
            for b in (-1,1):
                box(u+a*(width/2-.12),d+b*(length/2-.12),.03,.075,.075,.73,OAK)
        box(u,d,.76,width,length,.064,(.61,.44,.26))
    u,d=layout.reading_table(room)
    table(u,d,2.14,1.12)
    for side in (-1,1):
        chair(u+side*.32,d+side*.87,side)
        box(u+side*.32,d+side*.32,.824,.41,.31,.025,NAVY)
        box(u+side*.32,d+side*.32,.85,.39,.28,.012,CREAM)
    box(u,d,.824,.05,.05,.47,BRASS)
    box(u,d,1.28,.73,.21,.1,JADE)
    box(u,d,1.26,.68,.19,.024,(1.,.86,.56),.293)
    table(-w*.47,room.depth-.62,3.27,.95)
    for u,d in layout.terminals(room):
        computer(box,u,d,.824)
        chair(u,d-.86,-1)
    sign('CATALOG',-w*.47,room.depth-.05,1.94,2.48)
    sign('READING ROOM',w*.47,room.depth-.05,1.94,2.72)
