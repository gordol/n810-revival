"""Details generated only for the house being visited."""
import math

from pnw import decor
from pnw.home_interior import HALF,FOYER,STOREY,DOOR


def furnish(room,face,seed,level=0):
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
    def disc(u,h,d,radius,tone):
        rim=[point(u,h+radius*math.cos(i*math.pi/8),d+radius*math.sin(i*math.pi/8))
             for i in range(16)]
        for a,b in zip(rim,rim[1:]+rim[:1]):face((point(u,h,d),a,b),tone,0.)
    oak=(.51,.31,.17)
    walnut=(.26,.145,.09)
    brass=(.72,.49,.23)
    white=(.91,.86,.75)
    teal=(.105,.235,.24)
    sage=(.41,.51,.45)
    ink=(.115,.15,.17)
    rust=(.62,.25,.14)
    steel_blue=(.40,.57,.63)
    # Keep the mapped building's finish choices stable on every visit.
    paper=decor.PRINTS[seed%len(decor.PRINTS)]
    cabinet=(teal,walnut,decor.COLORS[5],decor.COLORS[7])[(seed//7)%4]
    quilt=(teal,rust,decor.COLORS[6],steel_blue)[(seed//53)%4]
    sage=(sage,decor.COLORS[0],(.62,.51,.42),(.45,.45,.55))[(seed//97)%4]
    w,end,depth=room.width,room.end,room.depth
    y=-room.landing
    bottom=-STOREY
    ceiling=2.38
    flat(-HALF,HALF,0,FOYER,y,oak)
    flat(-HALF,HALF,0,end,ceiling,white)
    flat(-.59,.59,.15,.72,y+.008,teal)
    for u in (-HALF,HALF):
        side(u,bottom if room.basement else 0.,ceiling,0,end,sage)
    for l,r in ((-HALF,-DOOR),(DOOR,HALF)):
        front(l,r,y,ceiling,.035,white)
    front(-DOOR,DOOR,y+2.18,ceiling,.035,white)
    if room.floors>1:
        # Sliding lift doors on the left wall of the shared landing.
        for i in range(2):
            d=.16+.6*i
            side(-HALF+.03,.01,2.13,d,d+.59,(.36,.41,.42))
            side(-HALF+.04,.1,2.04,d+.04,d+.55,(.55,.58,.56))
        side(-HALF+.05,2.13,2.32,.16,1.35,ink)
        for i in range(room.floors):
            d=.24+i*.21
            side(-HALF+.06,2.17,2.27,d,d+.12,brass if i==level else steel_blue)
        if level:front(-DOOR,DOOR,0,2.18,.035,sage)
        else:
            from pnw.postal import lockers
            def bank(corners,tone):
                panel(*[(HALF-.20+d,h,.82-u) for u,h,d in corners],tone)
            lockers(bank,room.floors)
    if not room.basement:
        # Use the space reserved for a descending stair as a compact bath.
        finish(((-HALF,0,FOYER),(0,0,FOYER),(0,0,end),(-HALF,0,end)),4,'floor')
        finish(((0,0,FOYER),(HALF,0,FOYER),(HALF,0,end),(0,0,end)),6,'floor')
        side(0,0,ceiling,FOYER,end,white)
        front(-HALF,0,0,ceiling,FOYER,sage)
        front(-HALF,0,2.12,ceiling,end,white)
        box(-HALF,-.04,FOYER+.02,FOYER+.60,0,.82,oak)
        box(-HALF,-.04,FOYER+.02,FOYER+.63,.82,.08,white)
        flat(-1.1,-.45,FOYER+.1,FOYER+.5,.91,steel_blue)
        front(-1.3,-.22,1.07,2.04,FOYER+.03,steel_blue)
        box(-HALF,-1.36,FOYER+1.12,FOYER+1.53,0,.78,white)
        box(-1.36,-.96,FOYER+1.14,FOYER+1.51,0,.44,white)
    else:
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
    def wing(sign,floor,cap,tone):
        # Leave an aisle from the living room to the far wall, even when
        # using the narrow bedroom with a single bed.
        left,right=sorted((sign*HALF,sign*w))
        door=sign*room.passage
        front(left,door-.60,floor,cap,end,tone)
        front(door+.60,right,floor,cap,end,tone)
        front(door-.60,door+.60,floor+2.12,cap,end,tone)
        for u in (door-.61,door+.61):
            box(u-.045,u+.045,end-.045,end+.045,floor,2.17,white)
        box(door-.67,door+.67,end-.045,end+.045,floor+2.12,.09,white)
        side(sign*w,floor,cap,.10,end,tone)
        front(left,right,floor,cap,.10,tone)
        front(left,right,floor,floor+.12,.12,white)
        flat(left,right,.10,end,cap,white)
        finish(((left,floor,.1),(right,floor,.1),(right,floor,end),(left,floor,end)),
               6 if sign<0 and not floor else 4,'floor')
        flat(door-.25,door+.25,1.8,2.26,cap-.03,(1.,.84,.61),.293)
        if sign<0 and not floor:
            # Bed, quilt, turned-down sheet, pillows and a bedside lamp.
            a,b=-w+.08,min(-HALF-.86,-w+1.28)
            box(a,b,.14,.27,0,1.10,walnut)
            box(a,b,.27,2.39,.09,.23,walnut)
            box(a,b,.27,2.39,.32,.20,white)
            box(a-.02,b+.02,.91,2.42,.37,.21,quilt)
            box(a-.03,b+.03,.82,.98,.53,.07,white)
            for j in range(2):
                u=a+j*(b-a)/2
                box(u+.04,u+(b-a)/2-.04,.33,.71,.52,.13,white)
                flat(a,b,2.07+.09*j,2.11+.09*j,.59,brass)
            box(b+.04,b+.49,.16,.57,0,.52,oak)
            box(b+.23,b+.3,.30,.38,.52,.36,brass)
            # Flared linen shade with a warm emissive lip.
            def shade(i,y,r):
                a=i*math.pi/6
                return b+.265+r*math.cos(a),y,.35+r*math.sin(a)
            for i in range(12):
                panel(shade(i,.78,.19),shade(i+1,.78,.19),shade(i+1,1.07,.11),
                      shade(i,1.07,.11),(1.,.81,.52),.293)
            flat(a-.025,b+.025,.18,2.46,.008,(.21,.16,.12))
            finish(((left,.12,.13),(right,.12,.13),(right,cap,.13),(left,cap,.13)),paper,'wall')
        elif sign>0 and not floor:
            # Galley kitchen. The far counter has a sink and tap, the
            # adjoining run has drawers, a range and hanging cabinets.
            steel=(.52,.59,.60)
            box(left+.04,w-.03,.14,.73,0,.87,cabinet)
            box(left+.04,w-.03,.14,.76,.87,.05,white)
            flat(left+.32,left+1.06,.26,.65,.93,steel)
            flat(left+.39,left+.99,.32,.59,.94,ink)
            box(left+.66,left+.71,.2,.25,.93,.32,steel)
            box(left+.66,left+.71,.20,.42,1.23,.05,steel)
            finish(((left,.92,.14),(w,.92,.14),(w,1.54,.14),(left,1.54,.14)),5,'wall')
            box(w-.62,w-.04,.76,3.22,0,.87,cabinet)
            box(w-.65,w-.03,.76,3.24,.87,.05,white)
            box(w-.67,w-.03,.76,1.37,0,2.09,steel)
            side(w-.68,1.49,1.53,.76,1.37,ink)
            for y in (.84,1.64):box(w-.72,w-.67,.83,.86,y,.34,ink)
            for j in range(1,4):
                d=.78+j*.61
                box(w-.36,w-.035,d,d+.59,1.49,.73,oak)
                box(w-.39,w-.36,d+.08,d+.11,1.57,.21,brass)
                box(w-.65,w-.62,d,d+.59,.09,.73,ink if j==1 else sage)
                box(w-.68,w-.65,d+.14,d+.46,.71,.04,brass)
            # Lit rail under the upper cabinets and a cutting board.
            flat(w-.34,w-.09,1.41,3.18,1.48,(1.,.86,.62),.293)
            box(w-.56,w-.16,2.41,2.95,.92,.035,oak)
            for j in range(3):
                box(w-.31,w-.15,2.04+.12*j,2.14+.12*j,.92,.19+.03*j,(teal,white,rust)[j])
            flat(w-.61,w-.08,1.39,1.96,.93,ink)
            for u in (w-.52,w-.26):
                for d in (1.45,1.71):flat(u,u+.14,d,d+.14,.94,steel)
        elif sign<0:
            # Paired washer and dryer with a folding surface.
            for d in (.24,1.06):
                box(-w+.06,-w+.8,d,d+.78,floor,.87,white)
                disc(-w+.81,floor+.40,d+.39,.30,steel_blue)
                disc(-w+.82,floor+.40,d+.39,.255,ink)
                disc(-w+.83,floor+.40,d+.39,.20,teal)
                disc(-w+.84,floor+.46,d+.46,.06,steel_blue)
                side(-w+.81,floor+.72,floor+.81,d+.05,d+.73,sage)
            box(-w+.04,-w+.86,.20,1.9,floor+.88,.06,oak)
            for j,color in enumerate((sage,white,teal)):
                box(-w+.18,-w+.73,.51,1.1,floor+.94+.09*j,.09,color)
        else:
            # Tub with tile surround, vanity, mirror and commode.
            box(left+.04,w-.04,.13,.83,floor,.51,white)
            flat(left+.15,w-.15,.2,.74,floor+.52,steel_blue)
            finish(((left,floor+.52,.14),(w,floor+.52,.14),(w,cap,.14),(left,cap,.14)),5,'wall')
            box(w-.55,w-.05,1.,1.88,floor,.85,oak)
            box(w-.6,w-.04,.99,1.89,floor+.85,.08,white)
            flat(w-.49,w-.12,1.17,1.73,floor+.94,steel_blue)
            side(w-.05,floor+1.15,floor+2.13,1.,1.9,steel_blue)
            box(w-.26,w-.06,2.25,2.72,floor,.84,white)
            box(w-.63,w-.23,2.27,2.70,floor,.46,white)

    levels=((bottom,teal),(0.,sage)) if room.basement else ((0.,sage),)
    for floor,tone in levels:
        cap=floor+ceiling
        for sign in (-1,1):
            if room.wings:wing(sign,floor,cap,tone)
            else:front(sign*HALF,sign*w,floor,cap,end,tone)
        walkout=room.rear and floor==bottom
        flat(-w,w,end,depth,cap,white)
        if floor==0:
            finish(((-w,0,end),(w,0,end),(w,0,depth),(-w,0,depth)),6,'floor')
        else:
            flat(-w,w,end,depth,floor,(.43,.39,.33))
            for l,r in (((-w,-DOOR),(DOOR,w)) if walkout else ((-w,w),)):
                finish(((l,floor,depth-.01),(r,floor,depth-.01),
                        (r,cap,depth-.01),(l,cap,depth-.01)),7,'wall')
        flat(-1.34,1.34,end+.43,depth-.37,floor+.01,rust)
        flat(-1.26,1.26,end+.51,depth-.45,floor+.016,(.68,.53,.36))
        for u in (-w,w):side(u,floor,cap,end,depth,tone)
        if walkout:
            for u in (-DOOR,DOOR):
                box(u-.05,u+.05,depth-.07,depth+.05,floor,2.16,white)
            front(-DOOR,DOOR,floor+2.16,cap,depth-.02,white)
        else:
            front(-w,w,floor,cap,depth-.005,tone)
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
        if walkout:
            flat(-.75,.75,depth-1.03,depth-.04,floor+.03,teal)
        elif floor==bottom:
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
        if not floor and room.wings:
            # A writing desk and stool set against the rear wall.
            flat(-.88,.88,depth-.77,depth-.02,.022,(.22,.16,.11))
            box(-.78,.78,depth-.55,depth-.04,.73,.065,oak)
            for u in (-.71,.64):
                for d in (depth-.52,depth-.16):box(u,u+.07,d,d+.07,0,.73,walnut)
            box(-.35,.35,depth-.70,depth-.35,.40,.075,quilt)
            for u in (-.30,.25):box(u,u+.05,depth-.64,depth-.38,0,.4,walnut)
            for i,tint in enumerate((teal,white,rust)):
                box(.30,.62,depth-.44,depth-.14,.796+.05*i,.048,tint)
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
