"""Rebuild a pedestrian's background from their persistent street identity."""
from typing import NamedTuple

from pnw.street_stories import character

NAMES=('Jun','Emery','Alex','Lou','Sasha','Morgan','Avery','Kit','Maya','Lee','Max','Sam',
       'Theo','Ivy','Ren','Ash','Bea','Nico','Drew','Noor','Ari','Cam','Dev','Jo')
# Each interest fits one of the recorded voices' four story backgrounds.
PROJECTS=(
    ('photographing tracks after rain','drawing a trail map for my nephew',
     'counting owls at dusk','restoring an old footbridge'),
    ('rebuilding a coffee grinder','sketching people at the cafe',
     'collecting old diner signs','writing a neighborhood trivia quiz'),
    ('recording ferry horns','fixing a vintage tabletop radio',
     'collecting bird calls','mixing a soundtrack for a silent movie'),
    ('growing rhubarb for pies','teaching my cousin to bake bread',
     'copying my grandmother’s recipes','trading sourdough starters'),
)
STYLE=('understated and wry','quick to laugh','quietly precise','chatty and curious',
       'fond of puns','blunt but kind')


class Resident(NamedTuple):
    name:str
    work:str
    project:str
    style:str


def resident(who,code=None):
    from pnw.professions import catalog,profession
    seed=int(who,16)
    def pick(options):
        nonlocal seed
        seed,i=divmod(seed,len(options))
        return options[i]
    name=pick(NAMES)
    seed//=12  # Preserve the interests and voice styles of existing neighbors.
    job=catalog()[code] if code else profession(who)
    return Resident(name,job.role.lower(),pick(PROJECTS[character(who)]),pick(STYLE))
