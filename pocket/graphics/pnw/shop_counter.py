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
        self.destination=min((d for d in view.neighborhood.doors if 18<math.dist((d.x,d.z),(room.x,room.z))<400),
                             key=lambda d:math.dist((d.x,d.z),(room.x,room.z)),default=None)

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
            message=f'Delivered · earned $8 · balance ${v.wallet}'
        elif label==self.offer and not v.food_order:
            d=self.destination
            v.food_order=d.name,d.x,d.z
            message=f'Delivery for {d.name}'
        else:return label!='Back'
        v.photo_hint=message;v.hint_until=v.age+4;v.pixel_dirty=True
        v.notebook=None
        return False
