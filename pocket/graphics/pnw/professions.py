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

    def rate(self,tier):
        # One station earns roughly one game hour.
        return max(1,round(self.cents[tier]/100))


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
    'library':('25-40','43-412'), 'school':('25-20','25-30'),
    'garden':('37-30','27-1023'), 'shelter':('39-20','31-9096'),
    'lodging':('43-408','37-2012','11-908'), 'museum':('25-40','39-70'),
    'fire_station':('33-20',), 'police':('33-305',), 'dmv':('43-403','43-405'),
}
RETAIL=('41-201','41-203','53-7065')


@lru_cache(maxsize=64)
def pool(kind):
    choices=STAFF.get(kind,RETAIL) if kind else ('',)
    return tuple(job for code,job in catalog().items() if code.startswith(choices))


def profession(who,kind=None):
    choices=pool(kind)
    return choices[int(who,16)%len(choices)]
