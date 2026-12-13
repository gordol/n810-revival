"""Visible open channels too narrow for the regional water polygon mask."""
import math
import re


def channel_width(tags):
    default={'stream':2.5,'river':10.,'canal':5.}.get(tags.get('waterway'))
    if not default or tags.get('tunnel','no')!='no' or tags.get('covered')=='yes':return 0.
    if tags.get('location')=='underground' or tags.get('intermittent')=='yes':return 0.
    width=re.fullmatch(r"(\d+(?:\.\d+)?)\s*(m|ft|')?",str(tags.get('width','')).strip())
    if not width:return default
    return min(32.,float(width[1])*(.3048 if width[2] in ('ft',"'") else 1.))


def channels(points,width):
    """Decimeter coordinates. Share bounded miter joins across tile boundaries."""
    previous=None
    normal=None
    for a,b in zip(points,points[1:]):
        dx,dz=b[0]-a[0],b[1]-a[1]
        length=math.hypot(dx,dz)
        if not length:continue
        side=dz/length,-dx/length
        nx,nz=normal or side
        scale=width*5/max(.75,1+nx*side[0]+nz*side[1])
        section=(*a,round((nx+side[0])*scale),round((nz+side[1])*scale))
        if previous:yield previous,section
        count=math.ceil(length/480)
        for i in range(1,count):
            nxt=(round(a[0]+dx*i/count),round(a[1]+dz*i/count),
                 round(side[0]*width*5),round(side[1]*width*5))
            yield section,nxt
            section=nxt
        previous,normal=section,side
    if previous:
        yield previous,(*b,round(normal[0]*width*5),round(normal[1]*width*5))


def draw_channel(start,end,ground,face,wet):
    steps=max(1,math.ceil(math.dist(start[:2],end[:2])/30))
    for i in range(steps+1):
        x,z,dx,dz=((a+(b-a)*i/steps)/10 for a,b in zip(start,end))
        wet.add((math.floor(x/4),math.floor(z/4)))
        # Follow both banks and the bed on steep cross slopes.
        row=[(u,ground(u,v)+.095,v) for u,v in ((x-dx,z-dz),(x,z),(x+dx,z+dz))]
        if i:
            for j in (0,1):
                a,b,c,d=prev[j],row[j],row[j+1],prev[j+1]
                face((a,b,c,a,c,d),(.12,.32,.39),.192)
        prev=row


def fit_crossing(values,size,step,left,bottom,x,z,dx,dz,width):
    """Carry the grade between the two approaches across a buried stream."""
    reach=max(16.,step*2.5)
    def index(u,v):
        i,j=round((u-left)/step),round((v-bottom)/step)
        if 0<=i<size and 0<=j<size:return j*size+i
    anchors=[]
    for direction in (-1,1):
        k=index(x+direction*reach*dx,z+direction*reach*dz)
        if k is None or not -500<values[k]<6000:return
        anchors.append(values[k])
    if abs(anchors[1]-anchors[0])>reach*.28:return
    radius=math.ceil((reach+width)/step)+2
    center=index(x,z)
    if center is None:return
    cx,cz=center%size,center//size
    for j in range(max(0,cz-radius),min(size,cz+radius+1)):
        for i in range(max(0,cx-radius),min(size,cx+radius+1)):
            u,v=left+i*step-x,bottom+j*step-z
            along=u*dx+v*dz
            across=abs(u*dz-v*dx)
            if abs(along)>=reach or across>=width+step+2:continue
            t=(1+along/reach)*.5
            level=(1-t)*anchors[0]+t*anchors[1]
            k=j*size+i
            # Only fill depressions. Leave crests and missing data untouched.
            if -500<values[k]<level:
                blend=min(1.,(width+step+2-across)/max(2.,step))
                values[k]+=(level-values[k])*blend


def fit_culverts(path,values,size,step,left,bottom):
    """Use only explicit underground crossings of ground-level mapped roads."""
    import json,sqlite3,zlib
    from pnw.regional_roads import tile
    if not path or not path.is_file():return
    extent=step*(size-1)
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='features'").fetchone():return
        for i in range(math.floor((left-64)/512),math.floor((left+extent+64)/512)+1):
            for j in range(math.floor((bottom-64)/512),math.floor((bottom+extent+64)/512)+1):
                for blob, in db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='culvert'",(i,j)):
                    a,b,c,d=json.loads(zlib.decompress(blob))
                    for u,v,dx,dz,l2,w in tile(path,i,j):
                        det=dx*(d-b)-dz*(c-a)
                        if abs(det)<.25*math.sqrt(l2)*math.hypot(d-b,c-a) or not det:continue
                        t=((a-u)*(d-b)-(b-v)*(c-a))/det
                        f=((a-u)*dz-(b-v)*dx)/det
                        if 0<=t<=1 and 0<=f<=1:
                            length=math.sqrt(l2)
                            fit_crossing(values,size,step,left,bottom,u+t*dx,v+t*dz,dx/length,dz/length,w)
