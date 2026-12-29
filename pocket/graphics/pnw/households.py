"""Generate fictional households from independent area-level distributions."""
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple


class Background(NamedTuple):
    companion:str
    local_birth:bool
    budget:int


@lru_cache(maxsize=1)
def areas():
    path=Path(__file__).resolve().parents[1]/'assets'/'households.tsv'
    with path.open() as source:
        return {zone:tuple(map(int,values)) for zone,*values in map(str.split,source)}


@lru_cache(maxsize=2048)
def background(who,postcode):
    # ZCTAs approximate postal areas. No assignment from a neighboring ZIP.
    code=postcode.partition(';')[0].strip()
    if len(code)==10 and code[5]=='-' and code[6:].isdigit():code=code[:5]
    if len(code)!=5:return
    values=areas().get(code)
    if not values:return
    alone,shared,couple,born,low,mid=values
    roll,origin,income=(int(who[i:i+6],16)%1000 for i in (0,6,12))
    role=('' if roll<alone else 'Housemate' if roll<shared else 'Partner' if roll<couple
          else ('Sibling','Cousin','Parent')[int(who[18:20],16)%3])
    return Background(role,origin<born,int(income>=low)+int(income>=mid))
