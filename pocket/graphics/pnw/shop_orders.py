"""Paid shopping uses the actual shelf hit test and a separate customer basket."""
from pnw.professions import Labor
import math
from pnw import shop_floor,shop_goods
from pnw.block_jobs import Round,Stop


class Shopping(Round):
    def __init__(self,room,ticket,curb=None):
        # Plan from the centre aisle. Each ticket names the product visible
        # at eye level halfway along the chosen shelf section.
        stops=[]
        items=[]
        for mid,a,b in shop_floor.rows(room):
            if abs(mid)>2:continue
            section=(ticket>>len(items))&1
            item=shop_goods.item(0 if mid<0 else 2,3,section)
            items.append(item)
            stops.append(Stop(room,'Pick '+item,room.point(math.copysign(.64,mid),a+(b-a)*(.25+.5*section))))
        milk=shop_goods.cooler_item(shop_goods.cooler(room,0),2)
        items.append(milk)
        stops.append(Stop(room,'Chiller · '+milk,room.point(0,room.depth-1.77)))
        u,_=next(shop_floor.lanes(room))
        stops.append(Stop(room,'Bag order' if curb else 'Hand over basket',room.point(u,.60)))
        if curb:stops.append(curb)
        self.items=tuple(items)
        super().__init__('Grocery pickup' if curb else 'Personal shopper',stops,Labor('53-7065.00',25 if curb else 20),room)

    def ready(self,m,v):
        if not super().ready(m,v):return False
        if m.stage>len(self.items):return True
        if m.stage==len(self.items):
            return self.employer.register(v)=='Checkout 1'
        found=shop_goods.focus(self.employer,v.camera)
        return found and found[0]==self.items[m.stage]

    def update(self,m,v):
        super().update(m,v)
        if m.stage<len(self.items) and super().ready(m,v) and not self.ready(m,v):
            m.title='Face '+self.items[m.stage]+' · '+('left shelf','right shelf','cooler')[m.stage]

    def work(self,m,v):
        if super().work(m,v):return True
        if v.shop_counter()!=self.employer:return False
        # A missed pick must not add a personal purchase or open checkout.
        v.photo_hint=m.title
        v.hint_until=v.age+2
        return True

    def completed(self,v):
        from pnw import neighbors
        v.street.memory.delivered(self.employer,neighbors.staff(v,self.employer))
        v.street.memory.save()
        return 'Delivered to car' if self.stops[-1].slot else 'Order ready for pickup'
