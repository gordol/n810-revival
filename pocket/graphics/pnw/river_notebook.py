"""Short, optional riverbank puzzles. Rule references are in field-companion.md."""
import textwrap

CARDS=(
 ('Two silver shapes hold still in the current. Where would you look for returning coho?',
  ('Downstream of Slippery Falls','Above the campground'),0,
  'A four-metre drop at Slippery Falls blocks the upriver run. Resident trout live up here.'),
 ('Your fly box clicks open by the park stream. Which pocket do you reach into?',
  ('The scented bait','The single barbless fly'),1,
  'Park streams allow artificial flies and lures with single-point barbless hooks. Choose lead-free tackle.'),
 ('A trout has a small fin between its back fin and tail. What is it?',
  ('Adipose fin','Second tail'),0,
  'On Washington Chinook and coho, a clipped adipose and healed scar identify a marked hatchery fish. Check the water, species and season before keeping a fish.'),
 ('The trail opens onto Tipsoo Lake. What comes out of your pack?',
  ('Fishing rod','Sketchbook'),1,
  'Tipsoo Lake is closed to fishing to protect its shores. A high lake can have different rules from its inlet.'),
 ('A bull trout slips into the net on an open park stream. What next?',
  ('Gently release it','Keep it for supper'),0,
  'Mount Rainier requires release of native stream fish. Bull trout have light spots and pale leading fin edges.'),
 ('Clear creek water, empty bottle. What goes on the camp stove?',
  ('Just an empty mug','Water for a rolling boil'),1,
  'Clear water can carry Giardia. CDC recommends a rolling boil for 1 minute, or 3 minutes above 6,500 feet.'),
 ('Two fish are working over a pale patch of gravel. Where do you settle?',
  ('Back on the bank to watch','Right on the gravel'),0,
  'That gravel may be a spawning nest. The park prohibits fishing for spawning fish.'),
 ('A November morning at the Ohanapecosh campground. What goes in your hand?',
  ('Binoculars','A fishing rod'),0,
  'The published park stream season here ends October 31. Check current NPS alerts before a real outing.'),
)


class RiverNotebook:
    def __init__(self):
        self.page=0
        self.answer=None
        self.score=0
        self.actions={}

    def lines(self,width):
        self.actions={}
        question,choices,correct,story=CARDS[self.page]
        rows=['River stones   '+str(self.score)+' / '+str(len(CARDS)),'']
        rows.extend(textwrap.wrap(question,max(15,width-2)))
        if self.answer is None:
            for i,choice in enumerate(choices):
                start=len(rows)
                rows.extend(('',*textwrap.wrap('[ '+choice+' ]',max(15,width-2)),''))
                self.actions.update((j,i) for j in range(start,len(rows)))
        else:
            rows.extend(('', 'A smooth river stone!' if correct==self.answer else 'A clue for next time.',''))
            rows.extend(textwrap.wrap(story,max(15,width-2)))
            start=len(rows)
            rows.extend(('','[ Next pebble ]' if self.page+1<len(CARDS) else '[ Finish ]',''))
            self.actions.update((j,2) for j in range(start,len(rows)))
        self.actions[len(rows)]=3
        return tuple(rows+['[ Back to the fox ]'])

    def tap(self,y):
        action=self.actions.get(y)
        if action==3:return False
        if action in (0,1) and self.answer is None:
            self.answer=action
            if action==CARDS[self.page][2]:self.score+=1
        elif action==2:
            self.page+=1;self.answer=None
            if self.page==len(CARDS):return False
        return True


PLANTS={
    'lupine':('Broadleaf lupine','Look for blue-purple pea flowers packed in rings up a tall spike.'),
    'paintbrush':('Magenta paintbrush','The bright pink-red tips are bracts, small leaves surrounding the flowers.'),
    'avalanche_lily':('Avalanche lily','Six white petals curve back around yellow anthers. Watch for these lilies where snow has melted.'),
    'blueberry':('Blueberry shrub','Look for round blue berries among the leaves on the trail to the fox.'),
    'douglas_fir':('Douglas-fir','Look for a thick furrowed trunk and daylight between the big lower branches.'),
    'western_hemlock':('Western hemlock','Follow the treetop to its slender tip. It bends over like a nodding head.'),
    'nurse_log':('Nurse log','Look for a row of seedlings rooted in the moss. This fallen trunk holds water as its wood decays.'),
    'conifer':('Evergreen conifer','Step under the low branches and look up through the layers of needles.'),
    'fern':('Forest fern','Look down near the forest floor. Each spreading frond divides into smaller leaflets.'),
}


def record_plant(key):
    from data_paths import rainier_cache
    if key not in PLANTS:raise ValueError('Unknown plant')
    folder=rainier_cache()/'plants'
    folder.mkdir(parents=True,exist_ok=True)
    (folder/key).touch(exist_ok=True)


FISH={'trout','brook_trout'}


def record_catch(target):
    from data_paths import rainier_cache
    species=target.partition('#')[0]
    if species not in FISH:raise ValueError('Unknown catch')
    folder=rainier_cache()/'catches'
    folder.mkdir(parents=True,exist_ok=True)
    (folder/species).touch(exist_ok=True)


def record_legend(site):
    from data_paths import rainier_cache
    folder=rainier_cache()/'legends'
    folder.mkdir(parents=True,exist_ok=True)
    (folder/('octopus-hoh' if site=='hoh' else 'octopus-valley')).touch(exist_ok=True)


class DiscoveryBook:
    def __init__(self,view):
        from data_paths import rainier_cache
        from pnw.river_explore import photo_paths
        from pnw.wildlife_models import NAMES
        self.view=view
        self.photos=photo_paths()
        animals={p.stem.rsplit('-',1)[0] for p in self.photos}
        plants=rainier_cache()/'plants'
        caught={k for k in FISH if (rainier_cache()/'catches'/k).is_file()}
        self.entries=sorted([(NAMES[k],k,'Landed at the trout pool.' if k in caught else '[ See my photograph ]')
                             for k in animals|caught if k in NAMES]+
                            [(name,k,clue) for k,(name,clue) in PLANTS.items() if (plants/k).is_file()])
        legends=rainier_cache()/'legends'
        hoh=(legends/'octopus-hoh').is_file()
        valley=(legends/'octopus-valley').is_file()
        if hoh or valley:
            clue=('Both spotted! Sixteen arms. Still no sign of my missing mitten.' if hoh and valley else
                  'A cousin has been spotted near the Ohanapecosh berry trail.' if hoh else
                  'Look for its cousin among the mossy snags of the Hoh.')
            self.entries.append(('Tree octopus · legend','octopus',clue))
        self.page=0
        self.damaged=set()

    @property
    def preview(self):
        if not self.entries:return None
        key=self.entries[self.page][1]
        return next((p for p in self.photos if p not in self.damaged and p.stem.rsplit('-',1)[0]==key),None)

    def lines(self,width):
        return ()

    def turn_page(self,step):
        if self.entries:self.page=(self.page+step)%len(self.entries)

    def tap_xy(self,x,y):
        from pnw.river_overlay import book_layout,hit
        window=self.view.host.window(self.view.name)
        page,buttons=book_layout(window.w-2,window.h-3)
        for action,_,bounds in buttons:
            if not hit(bounds,x,y):continue
            if action=='close':return False
            if action=='album' and self.photos:
                self.view.album_book=self
                self.view.album=self.photos.copy()
                self.view.album_index=0
                self.view.album_loaded=None
                return False
            if action in ('prev','next') and self.entries:
                self.turn_page(1 if action=='next' else -1)
            return True
        if not hit(page,x,y):return False
        if self.preview:
            key=self.entries[self.page][1]
            self.view.album_book=self
            self.view.album=[p for p in self.photos if p.stem.rsplit('-',1)[0]==key and p not in self.damaged]
            self.view.album_index=0
            self.view.album_loaded=None
            return False
        return True
