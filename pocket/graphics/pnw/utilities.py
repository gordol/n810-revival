"""Low-poly utility landmarks share the static neighborhood mesh."""
import math


def draw(rows,ground,face):
    steel=(.36,.39,.39)
    def beam(a,b,r,color=steel):
        dx,dy,dz=(q-p for p,q in zip(a,b))
        flat=math.hypot(dx,dz)
        length=math.hypot(flat,dy)
        if length<.01:return
        ux,uz=(dz/flat,-dx/flat) if flat>.001 else (1.,0.)
        side=(-uz*dy/length,-flat/length,ux*dy/length)
        for normal in ((ux,0.,uz),side):
            n=[r*v for v in normal]
            aa,ab,ba,bb=[tuple(p[i]+sign*n[i] for i in range(3)) for p,sign in ((a,-1),(a,1),(b,-1),(b,1))]
            face((aa,ab,bb,aa,bb,ba),color,0.)
    for kind,x,z,h,*end in rows:
        y=ground(x,z)
        if kind=='wire':
            u,v,k=end;top=ground(u,v)+k
            dx,dz=u-x,v-z
            span=math.hypot(dx,dz)
            if span<1:continue
            nx,nz=dz/span,-dx/span
            for offset in (-1.6,1.6):
                prev=None
                for i in range(5):
                    t=i/4
                    p=(x+t*dx+nx*offset,(1-t)*(y+h)+t*top-min(8.,span*.025)*4*t*(1-t),z+t*dz+nz*offset)
                    if prev:beam(prev,p,.067,(.17,.19,.19))
                    prev=p
        elif kind=='pole':
            beam((x,y,z),(x,y+h,z),.17,(.33,.27,.19))
            beam((x-1.8,y+h,z),(x+1.8,y+h,z),.12)
        elif kind=='water_tower':
            r=min(12.,h*.22)
            for i in range(12):
                a,b=i*math.tau/12,(i+1)*math.tau/12
                def ring(t,level,radius):return x+radius*math.cos(t),y+h*level,z+radius*math.sin(t)
                p,q=ring(a,.7,r),ring(b,.7,r)
                e,f=ring(a,.94,r),ring(b,.94,r)
                face((p,q,f,p,f,e,p,q,(x,y+h*.55,z),e,f,(x,y+h,z)),(.63,.69,.68),0.)
                if i%3==0:beam(ring(a,0,r*.78),p,.32)
        else:
            radius=h*(.105 if kind=='tower' else .047)
            for i in range(4):
                a,b=i*math.pi/2,(i+1)*math.pi/2
                def leg(t,f):
                    r=radius*(1-.9*f)
                    return x+r*math.cos(t),y+h*f,z+r*math.sin(t)
                beam(leg(a,0),leg(a,1),.21)
                for j in range(4):beam(leg(a,j/4),leg(b,(j+1)/4),.13)
            if kind=='tower':
                beam((x-2.8,y+h,z),(x+2.8,y+h,z),.24)
            else:
                for dx,dz in ((.65,0),(-.65,0),(0,.65)):
                    beam((x+dx,y+h*.86,z+dz),(x+dx,y+h,z+dz),.34,(.72,.74,.75))
