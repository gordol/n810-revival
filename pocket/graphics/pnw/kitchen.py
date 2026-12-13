"""Small, reusable details for the kitchen counter and the camp table."""
import math
from pnw.world_edits import CAMP_TABLE,FIRE_RING,HEARTH

IRON=(.12,.16,.17)
CEDAR=(.49,.28,.13)
CHINA=(.94,.9,.78)
TEAL=(.12,.4,.39)
COPPER=(.68,.31,.14)


def supper(box,turn,u,v,y,meal):
    if not meal:return
    # Same recipe indices as the pantry. Leave the other place empty after sharing.
    dish,count=meal
    for i in range(count):
        a=u-.2+.4*i
        if dish in (1,4,11):
            cup=dish==11
            r=.064 if cup else .14
            turn(a,v,r,r,((.65,y),(1,y+.12),(.9,y+.12),(.84,y+.1),(0,y+.1)),TEAL)
            turn(a,v,r,r,((.86,y+.105),(0,y+.105)),(.25,.11,.05) if cup else CHINA)
            if cup:box(a+.075,v,y+.035,.04,.02,.065,TEAL)
            continue
        turn(a,v,.174,.174,((.72,y),(1,y+.026),(.68,y+.015),(0,y+.015)),CHINA)
        if dish==2:
            for j in range(3):
                h=y+.015+j*.029
                turn(a,v,.115,.115,((1,h),(.96,h+.025),(0,h+.025)),(.88,.58,.24))
            for j in range(4):
                turn(a+.048*math.cos(j*2),v+.052*math.sin(j*2),.019,.019,((1,y+.10),(0,y+.128)),(.18,.18,.38))
        elif dish in (5,6,10):
            for j,tone in enumerate(((.87,.64,.34),(.43,.58,.17) if dish==6 else COPPER,(.94,.76,.45))):
                box(a,v,y+.02+.024*j,.145,.14,.023,tone)
        else:
            color={0:(.93,.44,.29),7:(.31,.59,.14),8:(.96,.81,.38),9:(.83,.21,.09)}.get(dish,COPPER)
            turn(a,v,.124,.081,((1,y+.018),(.84,y+.055),(0,y+.073)),color)
            turn(a+.035,v,.04,.038,((1,y+.067),(0,y+.083)),(.96,.83,.25))


def kitchen(box,turn,point,quad,meal):
    # Copper hood, warm task light and a rail of spice jars between the windows.
    turn(-.76,2.46,.59,.36,((1,2.22),(1,2.3),(.45,2.61),(.45,3.44)),COPPER)
    box(-.76,2.41,2.19,.75,.35,.04,CHINA,.293)
    box(.32,2.7,1.96,.88,.24,.052,CEDAR)
    for i,color in enumerate((TEAL,COPPER,CHINA,IRON)):
        x=.02+i*.19
        h=2.17+.05*(i%2)
        turn(x,2.69,.075,.075,((1,2.01),(1,h),(.8,h+.02)),color)
        turn(x,2.69,.065,.065,((1,h+.02),(1,h+.055),(0,h+.055)),CEDAR)
    # Enamel casserole with two lug handles and a domed lid.
    box(-1.,2.24,1.54,.46,.065,.033,IRON)
    turn(-1.,2.24,.17,.17,((.75,1.43),(1,1.47),(1,1.6),(.94,1.62),(.19,1.655)),TEAL)
    turn(-1.,2.24,.034,.034,((1,1.65),(1,1.693),(0,1.693)),IRON)
    box(-1.65,2.25,1.385,.86,.56,.035,CEDAR)
    supper(box,turn,-1.65,2.25,1.422,meal)
    # Fresh herbs in a terracotta pot.
    turn(.32,2.45,.133,.133,((.71,1.385),(1,1.61),(0,1.61)),COPPER)
    for j in range(9):
        a=j*2.4
        def leaf(r,b,h):
            return point(.32+r*math.cos(a)-b*math.sin(a),2.45+r*math.sin(a)+b*math.cos(a),h)
        quad(leaf(0,0,1.6),leaf(.1,.052,1.78),leaf(.2,0,1.81+.08*(j%3)),leaf(.1,-.052,1.78),(.18,.38+.04*(j%4),.12))
    # Woven runner in front of the sink.
    box(-1.67,1.26,.409,3.22,.85,.009,(.23,.37,.38))
    for side in (-1,1):
        for j in range(3):box(-1.67+side*(1.34+.083*j),1.26,.418,.039,.85,.005,CHINA)


def campsite(o,grade,box,turn,point,quad,meal):
    u,v=CAMP_TABLE
    y=grade(u,v)+.83
    for side in (-1,1):
        for end in (-1,1):
            a,b=u+side*.52,v+end*.24
            bottom=grade(a,b)-.08
            box(a,b,bottom,.054,.054,y-bottom,IRON)
    for j in range(5):box(u,v+(j-2)*.143,y-.047,1.25,.137,.047,CEDAR)
    supper(box,turn,u,v,y+.002,meal)
    u,v=FIRE_RING
    y=grade(u,v)
    turn(u,v,.46,.46,((1,y-.23),(1,y+.047),(0,y+.047)),IRON)
    for i in range(10):
        a=i*math.tau/10
        shade=.31+.04*(i%4)
        turn(u+.44*math.cos(a),v+.44*math.sin(a),.15,.14,
             ((1,y-.19),(1,y+.12),(.72,y+.2),(0,y+.235)),(shade,shade,shade*.93))
    if o.key&HEARTH:
        for side in (-1,1):
            box(u,v+.105*side,y+.05,.57,.13,.117,CEDAR)
            def flame(t,h):return point(u+t,v+t*side,y+h)
            quad(flame(-.32,.12),flame(.32,.12),flame(.32,.96),flame(-.32,.96),CHINA,.297)
