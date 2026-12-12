"""Street-level architecture and winter decorations around Front Street Park."""
import math

from pnw.homes import SNOW_ROOF_MATERIAL
from pnw import building_styles
from pnw.terrain import location

GAZEBO = location('sound', 47.5955835, -120.66196345)
# Direction of the pedestrian shopping street, southwest to northeast.
EAST, NORTH = .79, .613
TIMBER = (.23, .105, .052)
GOLD = (1., .76, .39)
LIGHT = .291
WINDOW = .293


def street_coordinates(x, z):
    dx, dz = x - GAZEBO[0], z - GAZEBO[1]
    return dx * EAST + dz * NORTH, dx * NORTH - dz * EAST


def on_shop_row(x, z):
    return building_styles.district(x,z)=='alpine'


def in_park(x, z):
    along, across = street_coordinates(x, z)
    return -50 < along < 64 and -20 < across < 14


def quad(face, a, b, c, d, color, material=0.):
    face((a, b, c, a, c, d), color, material)


def bulbs(face, start, end, color=GOLD, spacing=.64, size=.11):
    """Fold each little diamond along its vertical axis so it catches either street view."""
    count = max(1, math.ceil(math.dist(start, end) / spacing))
    for i in range(count):
        t = i / count
        x, y, z = (a + (b-a)*t for a, b in zip(start, end))
        top, base = (x, y+size, z), (x, y-size, z)
        face((top, (x+size,y,z), base, base, (x,y,z+size), top), color, LIGHT)


def gazebo(points, x, z, ground, face):
    """Use the eight mapped corners for the platform, posts, eaves and cupola."""
    floor = max(ground(*point) for point in points) + .14
    def ring(scale, height):
        return [(x + (u-x)*scale, floor+height, z + (v-z)*scale) for u, v in points]
    base, deck = ring(1., -.7), ring(1., 0.)
    soffit, fascia = ring(1.10, 3.45), ring(1.10, 3.73)
    collar, lantern, cap = ring(.20, 5.7), ring(.16, 6.22), ring(.23, 6.25)
    for i, (u, v) in enumerate(points):
        j = (i+1) % len(points)
        face(((x, floor, z), deck[i], deck[j]), (.57, .47, .34), 0.)
        quad(face, base[i], base[j], deck[j], deck[i], (.46, .38, .30))
        post = [(u+du, v+dv) for du, dv in ((-.15,-.15),(.15,-.15),(.15,.15),(-.15,.15))]
        for (a,b), (c,d) in zip(post, post[1:]+post[:1]):
            quad(face, (a,floor,b), (c,floor,d), (c,floor+3.5,d), (a,floor+3.5,b), TIMBER)
        # Short timber knee braces keep the bays open beneath the roof.
        for neighbor in (points[j], points[i-1]):
            dx, dz = neighbor[0]-u, neighbor[1]-v
            norm = math.hypot(dx,dz)
            end = (u+dx/norm*1.05, v+dz/norm*1.05)
            quad(face,(u,floor+2.30,v),(end[0],floor+3.45,end[1]),
                 (end[0],floor+3.66,end[1]),(u,floor+2.59,v),TIMBER)
        quad(face, soffit[i], soffit[j], fascia[j], fascia[i], TIMBER)
        quad(face, fascia[i], fascia[j], collar[j], collar[i], (.35,.19,.13), SNOW_ROOF_MATERIAL)
        quad(face, collar[i], collar[j], lantern[j], lantern[i], (.79,.63,.37))
        face((cap[i], cap[j], (x, floor+7.05, z)), (.33,.18,.13), SNOW_ROOF_MATERIAL)
        bulbs(face, fascia[i], fascia[j], spacing=.48)
        bulbs(face, cap[i], cap[j], spacing=.45)
        bulbs(face, fascia[i], collar[i], spacing=.60, size=.09)
    # A pendant lantern beneath the ridge is visible through the open bays.
    for a,b in zip(lantern,lantern[1:]+lantern[:1]):
        def shade(point, scale, level):
            return (x+(point[0]-x)*scale, floor+level, z+(point[2]-z)*scale)
        quad(face,shade(a,.30,3.35),shade(b,.30,3.35),shade(b,.46,3.82),shade(a,.46,3.82),
             (.97,.82,.55),WINDOW)
        face((shade(a,.46,3.82),shade(b,.46,3.82),(x,floor+4.15,z)),TIMBER,0.)
    return x,floor+3.55,z,3.55


def shopfront(points, top, height, seed, face, tags):
    """Fit a projecting, half-timbered gable to the edge facing Front Street."""
    walls = list(zip(points, points[1:]+points[:1]))
    direction = 1 if sum(a*d-c*b for (a,b),(c,d) in walls)>0 else -1
    best = None
    for a, b in walls:
        length = math.dist(a,b)
        if length < 4:
            continue
        dx, dz = (b[0]-a[0])/length, (b[1]-a[1])/length
        nx, nz = direction*dz, -direction*dx
        alignment = nz*EAST - nx*NORTH
        if alignment < .65:
            continue
        score = length*alignment
        if best is None or score > best[0]:
            best = (score, a, dx, dz, nx, nz, length)
    if best is None:
        return
    _, a, dx, dz, nx, nz, length = best
    def pt(s, h, depth=.12):
        return (a[0]+s*dx+depth*nx, top+h, a[1]+s*dz+depth*nz)
    def band(s1, h1, s2, h2, width):
        norm = math.hypot(s2-s1, h2-h1)
        ds, dh = width*(h1-h2)/norm/2, width*(s2-s1)/norm/2
        quad(face, pt(s1-ds,h1-dh,.19), pt(s2-ds,h2-dh,.19),
             pt(s2+ds,h2+dh,.19), pt(s1+ds,h1+dh,.19), TIMBER)
    width = min(length*.97, 15.)
    mid = length/2
    left, right = mid-width/2, mid+width/2
    rise = width*(.28+.035*(seed%4))
    face((pt(left,0),pt(right,0),pt(mid,rise)), building_styles.wall_color(tags,building_styles.PALETTES['alpine'][seed%4]), 0.)
    for end in (left,right):
        quad(face, pt(end,.08,.36), pt(mid,rise+.08,.36),
             pt(mid,rise+.08,-2.), pt(end,.08,-2.), building_styles.roof_color(tags,(.43,.23,.15)), SNOW_ROOF_MATERIAL)
        band(end,0,mid,rise,.23)
        bulbs(face, pt(end,-.03,.4), pt(mid,rise-.03,.4))
        quarter = (end+mid)/2
        band(quarter,0,quarter,rise*.48,.16)
        band(quarter,0,mid,rise*.62,.16)
    band(mid,0,mid,rise,.21)
    band(0,0,length,0,.28)
    if height >= 5.5:
        sill = -min(2.1,height-3.6)
        band(0,sill,length,sill,.20)
        bays = max(1,round(length/3.4))
        for i in range(bays+1):
            band(length*i/bays,sill,length*i/bays,0,.19)
        for i in range(bays):
            center = length*(i+.5)/bays
            half = min(.69,length/bays*.30)
            low, high = sill+.23, -.25
            if high-low < .55:
                continue
            for l,r in ((center-half,center-.045),(center+.045,center+half)):
                quad(face,pt(l,low,.21),pt(r,low,.21),pt(r,high,.21),pt(l,high,.21),
                     (.32,.41,.43),WINDOW)
            band(center-half-.12,low-.08,center+half+.12,low-.08,.16)
        if seed%3==0 and height>6:
            # A continuous carved-wood gallery above the shop doors.
            for level in (sill-.10,sill+.72):
                quad(face,pt(left,level,.70),pt(right,level,.70),
                     pt(right,level+.12,.70),pt(left,level+.12,.70),TIMBER)
            for i in range(math.ceil(width/.52)):
                s=left+.52*i
                quad(face,pt(s,sill,.69),pt(s+.12,sill,.69),
                     pt(s+.12,sill+.72,.69),pt(s,sill+.72,.69),TIMBER)
    bulbs(face, pt(0,-.16,.24), pt(length,-.16,.24), spacing=.85)


def tree_lights(face, x, y, z, shape):
    seed, _, deciduous, radius, height = shape
    if deciduous:
        for i in range(6):
            angle = i*math.tau/6
            base = (x, y+height*.31, z)
            tip = (x+radius*.85*math.cos(angle), y+height*(.68+.035*(i%3)), z+radius*.85*math.sin(angle))
            twig_light = (1.,.91,.74)
            bulbs(face, base, tip, twig_light, .43, .105)
            fork = tuple(.45*a+.55*b for a,b in zip(base,tip))
            for side in (-.52,.52):
                end = (x+radius*math.cos(angle+side),tip[1]+height*.09,z+radius*math.sin(angle+side))
                quad(face,(fork[0]-.04,fork[1],fork[2]),(fork[0]+.04,fork[1],fork[2]),
                     (end[0]+.02,end[1],end[2]),(end[0]-.02,end[1],end[2]),(.32,.24,.18))
                bulbs(face, fork, end, twig_light, .44, .085)
        bulbs(face, (x+.22,y+.35,z), (x+.16,y+height*.32,z), GOLD, .42)
    else:
        # The mapped evergreen southwest of the bandstand carries the starburst.
        centerpiece = math.dist((x,z),(GAZEBO[0]-16,GAZEBO[1]-5)) < 2.
        colors = ((1.,.28,.17), (.70,.41,1.), (.54,.70,1.), GOLD)
        if centerpiece:
            crown = (x, y+height+.44, z)
            for dx,dz in ((1.,0.),(0.,1.)):
                for i in range(8):
                    a = i*math.pi/4
                    side, up = math.sin(a),math.cos(a)
                    tip = (x+.66*side*dx, crown[1]+.66*up, z+.66*side*dz)
                    left = (x+.13*up*dx,crown[1]-.13*side,z+.13*up*dz)
                    right = (x-.13*up*dx,crown[1]+.13*side,z-.13*up*dz)
                    face((left,tip,right),(1.,.96,.80),LIGHT)
        for level in range(6):
            f = level/7
            r = radius*(1.-f)*1.06
            h = y+height*(.42+.58*f)
            loop = [(x+r*math.cos(i*math.tau/6), h, z+r*math.sin(i*math.tau/6)) for i in range(6)]
            for a,b in zip(loop,loop[1:]+loop[:1]):
                color = ((.67,.79,1.) if level%3==0 else (1.,.91,.75)) if centerpiece else colors[seed%4]
                bulbs(face, a, b, color, .46 if centerpiece else .6, .13)
