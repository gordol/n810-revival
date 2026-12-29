"""The neighborhood paper and counter inquiries share playable job listings."""
import math
from pnw.hiking import HikeMenu
from pnw.river_overlay import hit


def rack(room):
    if room.kind in ('cafe','bakery','market','post_office','laundry') and room.width>=2.1:
        return -1.55 if round(room.x+room.z)%2 else 1.55


def nearby(view):
    room=getattr(view.neighborhood,'room',None)
    if room and view.camera and not view.upper_room:
        side=rack(room)
        u,d=room.local(*view.camera[:2])
        if side is not None and d<-.25 and math.hypot(side-u,d+.6)<1.15:return room


def newsbox(room,ground,face):
    from pnw.market_visit import lettering
    from pnw.shop_floor import fixtures
    side=rack(room)
    if side is None:return
    floor=ground(*room.point(side,-.60))
    def panel(points,tint,material=0.):
        def vertex(point):
            u,h,v=point
            x,z=room.point(side+u,v)
            return x,floor+h,z
        a,b,c,d=map(vertex,points)
        face((a,b,c,a,c,d),tint,material)
    box,_=fixtures(panel)
    blue=(.05,.24,.38)
    box(0,-.6,0,.52,.4,.08,blue)
    box(0,-.6,.08,.28,.28,.51,blue)
    box(0,-.6,.59,.59,.46,.72,blue)
    box(0,-.6,1.31,.62,.49,.045,(.12,.38,.49))
    box(0,-.84,.64,.48,.028,.48,(.05,.09,.12))
    box(0,-.86,.66,.43,.025,.43,(.94,.90,.78))
    box(-.095,-.88,.81,.17,.02,.13,(.25,.38,.36))
    for i in range(6):
        box(.10,-.88,.94-.046*i,.16,.02,.012,(.22,.26,.28))
    lettering('NEWS',-.26,1.16,-.84,.10,panel,(1.,.92,.69),board_width=.52)
    lettering('JOBS',-.18,.98,-.89,.074,panel,(.13,.16,.18),board_width=.36)


class Classifieds(HikeMenu):
    size=4

    def __init__(self,view,*,seller=None,counter=None):
        super().__init__(view)
        from pnw.block_jobs import offers
        self.seller=seller
        self.front=not (counter or seller)
        self.counter=counter
        self.office=counter and counter.room.kind=='office'
        self.field=None
        self.loaded=None
        self.note=''
        self.page=0
        self.boxes=[]
        self.ads=list(counter.shifts.values() if counter else offers(view))
        self.ads.sort(key=lambda job:math.dist(job.stops[0].point,view.camera[:2]))
        if not counter:
            from pnw.local_news import briefs
            self.stories=tuple(briefs(view,self.ads))

    def browse(self,field):
        from pnw.placements import fields
        self.page=0
        self.field=field
        self.note=''
        if field is None:self.ads=list(self.counter.shifts.values())
        elif field=='':self.ads=list(fields())
        else:self.ads=fields()[field]

    def lines(self,width):
        if self.seller:return ('Local paper','Buy newspaper · $1','Back')
        if self.front:return ('Neighborhood Post',f'Help wanted · {len(self.ads)} listings','Back')
        start=self.page*self.size
        if self.loaded!=(self.field,self.page):
            self.loaded=self.field,self.page
            self.visible=self.ads[start:start+self.size]
            if self.field:
                from pnw.placements import Placement
                self.visible=[Placement(self.view,self.counter.room,job) for job in self.visible]
        pages=['Next page'] if len(self.ads)>self.size else []
        if self.office and self.field is None:pages.append('Browse all fields')
        if self.field=='':
            from pnw.placements import FIELDS
            names=[FIELDS[key] for key in self.visible]
        else:names=[job.label() for job in self.visible]
        return ('Help wanted',*names,*pages,'Back')

    def activate_row(self,index):
        from pnw.field_missions import start
        v=self.view
        rows=self.lines(80)
        if not 0<index<len(rows):return True
        if rows[index]=='Back':
            if self.field is not None:
                self.browse('' if self.field else None)
                return True
            if not self.counter and not self.front and not self.seller:
                self.front=True
                self.selected_row=None
                return True
            if self.counter:v.notebook=self.counter
            return bool(self.counter)
        if self.seller:
            if nearby(v)!=self.seller:return False
            if v.wallet<1:
                self.note='Need $1 · Free copy at mailboxes'
                return True
            v.wallet-=1
            v.career.save(v)
            v.newspaper=True
            self.seller=None
            self.front=True
            self.note=''
        elif self.front:self.front=False
        elif rows[index]=='Browse all fields':
            self.browse('')
        elif rows[index]=='Next page':
            self.page=(self.page+1)%math.ceil(len(self.ads)/self.size)
        elif self.field=='':
            self.browse(self.visible[index-1])
        else:
            self.note=start(v,self.visible[index-1])
            if self.note:return True
            v.photo_hint=v.career.mission.title
            v.hint_until=v.age+4
            return False
        self.selected_row=None
        return True

    def draw(self,ink,width,height):
        rows=self.lines(width)
        if self.front:
            from pnw.local_news import draw
            self.boxes=list(draw(ink,width,height,self.view,self.stories,rows,self.selected_row))
            return
        w=min(width-2,58)
        left=(width-w)/2
        dark,red=0x172D31,0x913C28
        mast='THE NEIGHBORHOOD POST   /   JOBS'
        hint='Choose a listing for directions'
        if self.seller:hint=f'Help wanted · {len(self.ads)} listings · Wallet ${self.view.wallet}'
        elif self.counter:
            mast=self.counter.room.name.upper()
            hint='Open shifts · Choose one to start'
            if self.office:
                from pnw.placements import FIELDS
                mast=FIELDS.get(self.field,'OFFICE PLACEMENTS').upper()
                hint='Choose a field' if self.field=='' else 'Desk shifts · Raises at 2 and 4 shifts per role'
            if self.counter.room.kind=='warehouse':
                hint='Trainee shift or repair class earns certification'
            if self.counter.room.kind=='school':hint='Practical course · Earn a repair certificate'
            from pnw.service_work import PLACES,standing
            if self.counter.room.kind in PLACES:
                count,_=standing(self.view,self.counter.room)
                hint='Open · All levels available' if self.view.career.open_mode else f'{count} done · Cover at 2 or 1 with a friend · Lead at 4'
        elif not self.ads:hint='No local work today'
        if not self.seller and len(self.ads)>self.size:mast+=f'   {self.page+1}/{math.ceil(len(self.ads)/self.size)}'
        top=1
        n=0 if self.seller else len(self.visible)
        step=min(3.6,(height-6)/(len(rows)-1))
        ink.fill((left,top,w,4.6+step*(len(rows)-1)),0xF6EED9FF)
        ink.label(left+2,top+.55,mast[:w-4],dark)
        ink.fill((left+2,top+1.9,w-4,.12),0x172D31FF)
        ink.label(left+2,top+2.45,(self.note or hint)[:w-4],red)
        self.boxes=[]
        for i,text in enumerate(rows[1:],1):
            y=top+3.95+(i-1)*step
            box=(left+1,y,w-2,step-.07)
            self.boxes.append(box)
            if i==(self.selected_row or 1):ink.fill(box,0xE5CC96FF)
            ink.fill((left+2,y,w-4,.055),0x948C79FF)
            if i<=n and self.field=='':
                from pnw.placements import fields
                count=len(fields()[self.visible[i-1]])
                ink.label(left+2,y+(step-1)/2,f'{text}  ({count})'[:w-4],dark)
            elif i<=n:
                job=self.visible[i-1]
                stop=job.stops[0]
                metres=round(math.dist(stop.point,self.view.camera[:2]))
                info=f'{metres} m · {stop.destination()}'
                if hasattr(job,'tier'):
                    info=f'Tier {job.tier+1} · {job.title}' if self.office else 'Desk · '+info
                if job.labor:info=job.labor.label()+' · '+info
                price=f'+${job.pay}' if job.pay else 'FREE'
                ink.label(left+2,y+.15,job.name[:w-len(price)-5],dark)
                ink.label(left+w-2-len(price),y+.15,price,red)
                if step>=2.15:ink.label(left+2,y+step/2,info[:w-4],dark)
            else:ink.label(left+2,y+(step-1)/2,text[:w-4],dark)

    def tap_xy(self,x,y):
        for i,box in enumerate(self.boxes,1):
            if hit(box,x+.5,y+.5):return self.activate_row(i)
        return True
