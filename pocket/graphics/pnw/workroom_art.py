"""Interior fittings. The same fixture centers are used for work and interaction."""
from pnw.shop_floor import fixtures
from pnw.workrooms import fixtures as locations, SECTIONS,BINS,DRAWER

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
    for side in (-1,1):
        strip(side*w*.52,2.48,3.2,w*.68)
        box(side*(w-.055),2.1,0,.1,4.2,.18,OAK)
    if room.kind=='bank':
        # The teller faces a customer across a stone-topped transaction island.
        box(0,4.13,.03,w*2,.08,3.2,JADE)
        for side in (-1,1):
            for j in range(int((w-1.46)/.13)):
                box(side*(w-.11-j*.13),4.03,.03,.067,.12,3.17,OAK)
            box(1.44*side,4.02,.06,.023,.10,3.11,BRASS)
        sign('MEMBER SERVICES',0,4.,2.36,2.7,JADE,.38)
        strip(0,4.,2.25,2.48)
        plinth(0,2.57,3.23,.78,1.02,OAK)
        for j in range(21):box(-1.46+.146*j,2.20,.14,.032,.064,.82,(.54,.35,.19))
        box(0,2.17,.91,3.14,.03,.022,BRASS)
        for key in DRAWER:
            u,d=sites[key]
            box(u,d,1.02,.54,.42,.022,DARK)
            if key.isdigit():
                box(u,d,1.043,.30,.21,.058,(.37,.52,.38))
                box(u,d,1.101,.08,.215,.004,BRASS)
            title=key if key.isdigit() else 'PAY' if key=='Pay client' else 'UNDO'
            sign(title,u,2.175,.74,.49,DARK,.17)
        # Staff terminal, raised privacy dividers and recessed downlights.
        box(1.33,2.86,1.02,.062,.08,.33,STEEL)
        box(1.33,2.84,1.25,.5,.065,.32,DARK)
        box(1.33,2.805,1.29,.445,.01,.24,(.12,.42,.42))
        for j in range(4):box(1.30,2.795,1.32+j*.05,.29,.01,.012,CREAM)
        for side in (-1,1):
            box(side*1.59,2.56,1.02,.04,.74,.55,JADE)
            box(side*1.59,2.56,1.57,.05,.76,.018,BRASS)
        return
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
        for j,key in enumerate(SECTIONS):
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
    box(0,4.13,0,2*w,.08,3.22,NAVY)
    sign('PARCEL DISPATCH',0,3.99,2.59,2*w-.6,NAVY,.46)
    box(0,4.01,2.49,2*w,.08,.058,RED)
    for k,key in enumerate(BINS):
        u,d=sites[key]
        span=w*.52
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
