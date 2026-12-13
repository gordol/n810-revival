"""Counter menus and a single active local delivery for the current game."""
import math
from pnw.hiking import HikeMenu

MENUS={'cafe':(('Coffee',3),('Pastry',4)), 'restaurant':(('Lunch special',12),('Soup and bread',7)),
       'bakery':(('Fresh bread',5),('Pastry',4)), 'bar':(('Fish and chips',12),('Ginger beer',4)),
       'brewery':(('Pretzel',5),('Ginger beer',4)), 'market':(('Fruit',2),('Sandwich',6)),
       'cinema':(('Popcorn',4),)}


ERRANDS={'post_office':'a parcel','hardware':'tools','garden':'seedlings',
         'library':'a book','retail':'a package','laundry':'clean laundry'}


CUISINES={'pizza':('Pizza slice','Side salad'),'mexican':('Tacos','Burrito'),'japanese':('Rice bowl','Miso soup'),
          'sushi':('Sushi roll','Miso soup'),'thai':('Pad thai','Green curry'),'chinese':('Dumplings','Fried rice'),
          'vietnamese':('Pho','Banh mi'),'indian':('Chana masala','Samosa'),'italian':('Pasta','Bruschetta'),
          'burger':('Burger','Fries'),'sandwich':('Deli sandwich','Soup'),'seafood':('Fish and chips','Chowder')}


def menu_for(room):
    for cuisine in room.cuisine.lower().split(';'):
        dishes=CUISINES.get(cuisine.strip())
        if dishes:return ((dishes[0],10),(dishes[1],6))
    return MENUS.get(room.kind,())


class CounterMenu(HikeMenu):
    def __init__(self,view,room):
        super().__init__(view)
        self.room=room
        self.items={f'{item}  ${price}':(item,price) for item,price in menu_for(room)}
        cargo=ERRANDS.get(room.kind,'lunch' if self.items else None)
        self.offer=None
        # Rotate work among nearby shops. Prefer an unserved door only
        # within a short walk of the closest available destination.
        street=getattr(view,'street',None)
        options=[(math.hypot(d.x-room.x,d.z-room.z),d) for d in view.neighborhood.doors]
        nearest=min((dist for dist,_ in options if 18<dist<400),default=400)
        self.destination=min(((dist,d) for dist,d in options if 18<dist<400 and dist<=nearest+50),
                             key=lambda pair:(street.memory.deliveries(pair[1]) if street else 0,pair[0]),
                             default=(0,None))[1]

        if cargo and self.destination:self.offer=f'Deliver {cargo} to {self.destination.name} (+$8)'

    def lines(self,width):
        v=self.view
        rows=[f'{self.room.name} · ${v.wallet}',*self.items]
        if v.food_order:
            target=v.food_order
            rows.append('Hand over order' if (self.room.x,self.room.z)==target[1:] else f'Deliver to {target[0]}')
        elif self.offer:rows.append(self.offer)
        return (*rows,'Back')

    def tap_xy(self,x,y):
        rows=self.lines(80)
        if not 0<=int(y)<len(rows):return True
        label=rows[int(y)];v=self.view
        if label in self.items:
            meal,price=self.items[label]
            if v.wallet<price:message='Insufficient funds'
            else:
                v.wallet-=price
                v.stamina=1.
                message=f'Enjoyed {meal.lower()} · ${v.wallet} left'
        elif label=='Hand over order' and v.food_order:
            v.wallet+=8;v.food_order=None
            if getattr(v,'street',None):v.street.delivered(self.room)
            message=f'Delivered · earned $8 · balance ${v.wallet}'
        elif label==self.offer and not v.food_order:
            d=self.destination
            v.food_order=d.name,d.x,d.z
            message=f'Delivery for {d.name}'
        else:return label!='Back'
        v.photo_hint=message;v.hint_until=v.age+4;v.pixel_dirty=True
        v.notebook=None
        return False
