"""Compact O*NET occupations, national wage bands and local casting."""
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple


class Occupation(NamedTuple):
    code:str
    title:str
    role:str
    source:str
    cents:tuple
    activities:tuple


# Cents per hour, 2026. Deliberately coarse game regions, not legal boundaries.
FLOORS={'Auto':0,'National':0,'Washington':1713,'Seattle':2130}
MULTIPLIERS=(1,1.5,2,3,5)


def wage_region(view,point=None):
    region=getattr(getattr(view,'career',None),'wage_region','Auto')
    if region!='Auto':return region
    if point is None:point=getattr(view,'camera',None)
    if not point or not getattr(view,'regional',False):return 'National'
    from pnw.street_map import coordinates
    lat,lon=coordinates(*point[:2])
    if 47.49<=lat<=47.735 and -122.42<=lon<=-122.25:
        return 'Seattle'
    # Approximate the Columbia River and Strait of Juan de Fuca.
    if -124.8<=lon<=-117.0 and 45.55<=lat<=49.01:
        south=46.2 if lon<-123 else 45.6 if lon<-120 else 46.
        north=48.34 if lon<-123.1 else 49.01
        if south<=lat<=north:return 'Washington'
    return 'National'


class Labor(NamedTuple):
    """A fixed estimate in game minutes. Round cents only on the whole ticket."""
    code:str
    minutes:int
    tier:int=1
    floor:int=0
    multiplier:float=1

    def quote(self,view,point=None):
        return self._replace(floor=FLOORS[wage_region(view,point)],
                             multiplier=getattr(getattr(view,'career',None),'earnings',1))

    @property
    def hourly(self):
        return max(self.floor,catalog()[self.code].cents[self.tier])

    @property
    def pay(self):
        return max(1,int((self.hourly*self.minutes*self.multiplier+3000)//6000))

    def label(self):
        return f'${self.hourly/100:.2f}/h · {self.minutes} min'+(f' ×{self.multiplier:g}' if self.multiplier!=1 else '')


@lru_cache(maxsize=1)
def catalog():
    path=Path(__file__).resolve().parents[1]/'assets'/'occupations.tsv'
    jobs={}
    for row in path.read_text(encoding='utf8').splitlines():
        code,title,role,source,low,mid,high,keys=row.split('\t')
        jobs[code]=Occupation(code,title,role,source,tuple(map(int,(low,mid,high))),
                              tuple(keys.split(',')) if keys!='-' else ())
    return jobs


# SOC prefixes describe the work a building can host. A general office
# employs office staff but may also place temps in any field.
STAFF={
    'office':('11-30','13-','15-','43-4','43-9'),
    'warehouse':('43-50','53-70','17-3024.01'), 'post_office':('43-505',),
    'laundry':('51-601','51-602'), 'cleaners':('51-601','51-602'),
    'cafe':('35-3023.01','35-3023.00'), 'bakery':('51-3011','35-3023'),
    'restaurant':('35-2014','35-303','35-101','35-90'), 'bar':('35-301','35-303'),
    'garage':('49-302',), 'health':('29-','31-'), 'bank':('43-307','13-20'),
    'library':('25-40','43-412'), 'school':('25-1','25-2','25-3','25-9','11-903'),
    'factory':('51-','17-2','49-90','11-305'),
    'farm':('45-20','11-901','19-101','45-101'),
    'brewery':('51-309','51-911'), 'dealer':('41-203','41-101','49-302'),
    'climbing':('39-903','27-202'), 'gallery':('27-101','25-40'),
    'cinema':('39-30','27-40'), 'fuel':('53-603','41-201'),
    'pet':('39-20','41-203'), 'hardware':('41-20','53-7065'),
    'market':('41-201','53-7065','51-302','35-202'),
    'garden':('37-30','27-1023'), 'shelter':('39-20','31-9096'),
    'lodging':('43-408','37-2012','11-908'), 'museum':('25-40','39-70'),
    'fire_station':('33-20',), 'police':('33-305',), 'dmv':('43-403','43-405'),
}
RETAIL=('41-201','41-203','53-7065')


# Preserve the survey tag even when a room shares fixtures with another trade.
SPECIALTIES={
    'telecom=data_center':('15-124','15-123','49-201'),
    'telecom=exchange':('49-202','49-9052','15-124'),
    'telecom=central_office':('49-202','15-124'),
    'power=plant':('51-801','17-207','49-90'),
    'office=lawyer':('23-',), 'office=architect':('17-10','17-3011'),
    'office=it':('15-12',), 'office=accountant':('13-20',),
    'office=research':('19-',), 'office=construction_company':('47-','11-902'),
    'office=insurance':('41-302','13-103'), 'office=estate_agent':('41-902',),
    'office=engineer':('17-2','17-3'), 'office=newspaper':('27-30','27-1024'),
    'office=logistics':('13-108','43-50','53-30'),
    'shop=bicycle':('49-3091','41-203'), 'shop=florist':('27-1023',),
    'amenity=dentist':('29-102','29-1292','31-9091'),
    'amenity=pharmacy':('29-105','29-2052','31-9095'),
}


@lru_cache(maxsize=128)
def pool(kind,category=''):
    if category.partition('=')[2] in ('data_center','data_centre','datacenter','datacentre'):
        category='telecom=data_center'
    choices=SPECIALTIES.get(category) or (STAFF.get(kind,RETAIL) if kind else ('',))
    return tuple(job for code,job in catalog().items() if code.startswith(choices))


def profession(who,kind=None,category=''):
    choices=pool(kind,category)
    return choices[int(who,16)%len(choices)]
