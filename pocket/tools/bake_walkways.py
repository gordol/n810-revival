"""Ground-level OSM sidewalk strips in the regional pack's decimetres."""
import math

from pnw.regional_roads import WIDTHS


def sidewalk_quads(points,tags):
    if not tags.get('highway') or any(tags.get(k,'no')!='no' for k in ('bridge','tunnel')) or tags.get('layer','0')!='0':
        return
    if tags.get('area')=='yes':return
    if tags.get('footway')=='sidewalk':
        offsets=[0.]
    else:
        half=WIDTHS.get(tags['highway'])
        if half is None:return
        both=tags.get('sidewalk:both',tags.get('sidewalk',''))
        offsets=[]
        for side,sign in (('left',1),('right',-1)):
            setting=tags.get('sidewalk:'+side,both)
            if setting in ('yes','both',side):offsets.append(sign*(half+1.)*10)
    if not offsets:return
    points=[p for i,p in enumerate(points) if not i or p!=points[i-1]]
    normals=[]
    for (x,z),(u,v) in zip(points,points[1:]):
        length=math.hypot(u-x,v-z)
        normals.append(((z-v)/length,(u-x)/length))
    if not normals:return
    joins=[normals[0]]
    for a,b in zip(normals,normals[1:]):
        divisor=1+a[0]*b[0]+a[1]*b[1]
        joins.append(((a[0]+b[0])/divisor,(a[1]+b[1])/divisor) if divisor>.35 else b)
    joins.append(normals[-1])
    for offset in offsets:
        for i,(a,b) in enumerate(zip(points,points[1:])):
            count=max(1,math.ceil(math.dist(a,b)/320))
            def edge(f):
                return [tuple(round(a[k]+f*(b[k]-a[k])+w*(joins[i][k]+f*(joins[i+1][k]-joins[i][k]))) for k in (0,1))
                        for w in (offset-9,offset+9)]
            left,right=edge(0.)
            for j in range(1,count+1):
                end_left,end_right=edge(j/count)
                yield (left,right,end_right,end_left)
                left,right=end_left,end_right


def row_trees(points):
    remaining=45.
    for (x,z),(u,v) in zip(points,points[1:]):
        length=math.hypot(u-x,v-z)
        while remaining<=length and length:
            yield round(x+(u-x)*remaining/length),round(z+(v-z)*remaining/length)
            remaining+=90
        remaining-=length
