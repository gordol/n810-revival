"""Details generated only for the house being visited."""
from pnw.home_interior import HALF,FOYER,STOREY,DOOR


def furnish(room,face):
    def point(u,y,d):
        x,z=room.point(u,d)
        return x,room.main+y,z
    def panel(a,b,c,d,tone,mat=0.):
        a,b,c,d=(point(*p) for p in (a,b,c,d))
        face((a,b,c,a,c,d),tone,mat)
    def finish(corners,style,axis):
        # The .299 shader reads print coordinates in metres from vertex tint.
        for i in (0,1,2,0,2,3):
            u,h,d=corners[i]
            face((point(u,h,d),),(.5+u*.1,.5+(h if axis=='wall' else d)*.1,style/16),.299)
    def flat(l,r,b,t,y,tone,mat=0.):
        panel((l,y,b),(r,y,b),(r,y,t),(l,y,t),tone,mat)
    def front(l,r,b,t,d,tone,mat=0.):
        panel((l,b,d),(r,b,d),(r,t,d),(l,t,d),tone,mat)
    def side(u,b,t,l,r,tone):
        panel((u,b,l),(u,b,r),(u,t,r),(u,t,l),tone)
    def box(l,r,b,t,y,h,tone):
        flat(l,r,b,t,y+h,tone)
        flat(l,r,b,t,y,tone)
        for u in (l,r):side(u,y,y+h,b,t,tone)
        for d in (b,t):front(l,r,y,y+h,d,tone)
    oak=(.51,.31,.17)
    walnut=(.26,.145,.09)
    brass=(.72,.49,.23)
    white=(.91,.86,.75)
    teal=(.105,.235,.24)
    sage=(.41,.51,.45)
    ink=(.115,.15,.17)
    rust=(.62,.25,.14)
    w,end,depth=room.width,room.end,room.depth
    y=-room.landing
    bottom=-STOREY
    ceiling=2.38
    flat(-HALF,HALF,0,FOYER,y,oak)
    flat(-HALF,HALF,0,end,ceiling,white)
    flat(-.59,.59,.15,.72,y+.008,teal)
    for u in (-HALF,HALF):
        side(u,bottom,ceiling,0,end,sage)
    for l,r in ((-HALF,-DOOR),(DOOR,HALF)):
        front(l,r,y,ceiling,.035,white)
    front(-DOOR,DOOR,y+2.18,ceiling,.035,white)
    # The divided stair has a low central wall with a timber cap. Its
    # underside closes off the void between the two different slopes.
    steps=8 if room.landing else 15
    for sign,target in ((-1,bottom),(1,0.)):
        l,r=sorted((.06*sign,HALF*sign))
        for j in range(steps):
            a=FOYER+(end-FOYER)*j/steps
            b=FOYER+(end-FOYER)*(j+1)/steps
            low=y+(target-y)*j/steps
            high=y+(target-y)*(j+1)/steps
            if low!=high:front(l,r,low,high,a,walnut)
            flat(l,r,a,b,high,oak)
            flat(l,r,a,a+.026,high+.005,brass)
        u=(HALF-.09)*sign
        if target!=y:
            for j in (0,steps//2,steps-1):
                d=FOYER+(end-FOYER)*(j+.5)/steps
                h=y+(target-y)*(j+.5)/steps+.85
                box(min(u,sign*HALF),max(u,sign*HALF),d-.023,d+.023,h-.04,.06,brass)
            for edge in (u-.036,u+.036):
                panel((edge,y+.84,FOYER),(edge,target+.84,end),(edge,target+.91,end),(edge,y+.91,FOYER),walnut)
            panel((u-.036,y+.91,FOYER),(u-.036,target+.91,end),
                  (u+.036,target+.91,end),(u+.036,y+.91,FOYER),oak)
    for u in (-.06,.06):
        panel((u,y,FOYER),(u,bottom,end),(u,1.,end),(u,y+1.,FOYER),white)
    panel((-.07,y+1.,FOYER),(.07,y+1.,FOYER),(.07,1.,end),(-.07,1.,end),walnut)
    front(-.06,.06,y,y+1.,FOYER,walnut)
    front(-.06,.06,bottom,1.,end,walnut)
    front(-HALF,0.,bottom+ceiling,.98,end,teal)
    box(-HALF,0.,end-.04,end+.04,.98,.07,oak)
    front(0.,HALF,bottom,0.,end,teal)
    for floor,tone in ((bottom,teal),(0.,sage)):
        cap=floor+ceiling
        for l,r in ((-w,-HALF),(HALF,w)):front(l,r,floor,cap,end,tone)
        flat(-w,w,end,depth,cap,white)
        if floor==0:
            finish(((-w,0,end),(w,0,end),(w,0,depth),(-w,0,depth)),6,'floor')
        else:
            flat(-w,w,end,depth,floor,(.43,.39,.33))
            finish(((-w,floor,depth-.01),(w,floor,depth-.01),
                    (w,cap,depth-.01),(-w,cap,depth-.01)),7,'wall')
        flat(-1.34,1.34,end+.43,depth-.37,floor+.01,rust)
        flat(-1.26,1.26,end+.51,depth-.45,floor+.016,(.68,.53,.36))
        for u in (-w,w):side(u,floor,cap,end,depth,tone)
        front(-w,w,floor,cap,depth,tone)
        front(-w,w,floor,floor+.14,depth-.03,white)
        for u in (-w+.025,w-.025):
            side(u,floor,floor+.14,end,depth,white)
            side(u,cap-.08,cap,end,depth,white)
        box(-w,w,depth-.1,depth-.02,cap-.09,.09,white)
        for n in range(9):
            u=(n-4)*.28
            c=teal if n%2 else rust
            for d in (end+.57,depth-.59):
                flat(u-.09,u+.09,d-.045,d+.045,floor+.022,c)
        # Recessed lighting and a framed landscape above the rug.
        for u in (-1.35,1.35):
            flat(u-.35,u+.35,end+.63,end+.86,cap-.018,(1.,.86,.59),.293)
        if floor==bottom:
            # A low media console, inset drawers, stereo and a glass screen.
            box(-1.28,1.28,depth-.46,depth-.035,floor+.1,.45,walnut)
            box(-1.31,1.31,depth-.48,depth-.035,floor+.55,.05,oak)
            for u in (-.87,.87):
                front(u-.36,u+.36,floor+.15,floor+.49,depth-.47,oak)
                front(u-.08,u+.08,floor+.36,floor+.39,depth-.49,brass)
                box(u-.095,u+.095,depth-.32,depth-.1,floor,.1,ink)
            front(-.45,.45,floor+.22,floor+.41,depth-.47,ink)
            front(.2,.31,floor+.29,floor+.32,depth-.49,(.35,.82,.78),.293)
            box(-.88,.88,depth-.16,depth-.035,floor+.85,1.02,ink)
            front(-.84,.84,floor+.89,floor+1.83,depth-.17,(.075,.13,.17))
            for u in (-1.11,1.11):
                box(u-.10,u+.10,depth-.32,depth-.06,floor+.6,.39,ink)
        else:
            front(-.94,.94,floor+.88,floor+1.94,depth-.05,walnut)
            front(-.88,.88,floor+.94,floor+1.88,depth-.063,(.69,.76,.73))
            for offset,color in ((.0,(.33,.44,.45)),(.08,(.16,.31,.29))):
                d=depth-.07-offset*.1
                panel((-.88,floor+.94,d),(-.3+offset*9,floor+1.71-offset*3,d),
                      (.88,floor+1.07,d),(.88,floor+.94,d),color)
        # Bookcase and upholstered reading bench on opposite sides.
        rows=2 if floor==bottom else 4
        box(w-.99,w-.1,depth-.44,depth-.06,floor,.42*rows+.12,walnut)
        for j in range(rows):
            h=floor+.12+j*.42
            for k,color in enumerate((rust,ink,white,brass,teal)):
                u=w-.91+.14*k
                front(u,u+.12,h,h+.22+.04*((k+j)%3),depth-.46,color)
            box(w-.99,w-.1,depth-.50,depth-.04,h-.06,.06,oak)
        box(-w+.08,-w+1.,depth-1.06,depth-.07,floor,.38,ink)
        box(-w+.08,-w+1.,depth-.36,depth-.07,floor+.38,.56,rust)
        box(-w+.12,-w+.96,depth-1.07,depth-.36,floor+.38,.12,rust)
        for u in (-w+.08,-w+.86):box(u,u+.14,depth-1.04,depth-.25,floor+.4,.26,rust)
    flat(-.32,.32,.48,.77,ceiling-.02,(1.,.82,.60),.293)
