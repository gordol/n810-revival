"""Local career, worksites and vehicle service. No network or map writes."""
from dataclasses import asdict,astuple,dataclass
import os
import json
from pnw.professions import Labor,FLOORS,MULTIPLIERS,wage_region
import math
from pathlib import Path
import tempfile

from pnw.expeditions import Journal
from pnw.fieldcraft import Fieldbook
from pnw.field_trips import Circle
from pnw.street_jobs import Callout,accept
from pnw import block_jobs,domestic,field_missions,yard_state,town,world_edits
from pnw.garage import Bays,paint_name,buy,inventory


def site(value):
    name,x,z=value
    if not isinstance(name,str) or not math.isfinite(x) or not math.isfinite(z):raise ValueError
    return name,x,z


# Diagnosis, matching supply kit and labor step for mapped trade jobs.
TRADES={
    'garage':('Weak battery','Battery','Replace battery'),
    'dealer':('Damaged wheel','Wheel set','Fit new wheel'),
    'hardware':('Damaged plaster','Wall patch','Refinish walls'),
    'garden':('Cracked paving','Paving tiles','Lay new path'),
}


@dataclass
class Project:
    client: tuple
    depot: tuple
    loss: bool
    owner: bool
    stage: int=0
    remaining: float=0.
    crew: bool=False
    trade: str=''
    floor: int=0
    multiplier: float=1

    @property
    def company(self):
        if self.owner:return 'Your firm'
        if self.trade in ('garage','dealer'):return 'Motor Works'
        if self.trade:return 'Home Repair'
        return 'Tideworks' if self.loss else 'Cedar Build'

    @property
    def scope(self):
        if self.trade:return TRADES[self.trade][0]
        return 'Impact cleanup' if self.loss else 'Storefront retrofit'

    @property
    def labor(self):
        return self.base._replace(floor=self.floor,multiplier=self.multiplier)

    @property
    def base(self):
        if self.trade in ('garage','dealer'):return Labor('49-3023.00',60)
        if self.trade=='hardware':return Labor('47-2081.00',120)
        if self.trade=='garden':return Labor('47-2051.00',180)
        return Labor('47-2061.00',240) if self.loss else Labor('47-2031.00',240)

    @property
    def materials(self):
        return {'garage':150,'dealer':240,'hardware':35,'garden':110}.get(self.trade,75 if self.loss else 300)

    @property
    def gross(self):
        subtotal=self.materials+self.labor.pay
        return subtotal+round(subtotal*.20) if self.owner else subtotal

    @property
    def expenses(self):return self.materials+(self.labor.pay if self.crew else 0)

    @property
    def pay(self):return self.gross-self.expenses

    @property
    def target(self):return self.depot if self.stage==1 else self.client

    @property
    def action(self):
        if self.stage==3 and self.remaining>0:return f'Work in progress · {math.ceil(self.remaining)} s'
        if self.trade:
            _,kit,work=TRADES[self.trade]
            return ('Inspect damage','Collect '+kit,work,'Check work and invoice')[self.stage]
        return ('Survey frontage','Collect materials','Begin installation','Sign off work')[self.stage]


class Career:
    def __init__(self):
        self.path=None
        self.edits=[]
        self.household=domestic.Household()
        self.circle=Circle()
        self.journal=Journal()
        self.fieldbook=Fieldbook()
        self.edition=0
        self.project=None
        self.built=set()
        self.policy=0
        self.claims=0
        self.owner=False
        self.profit=0
        self.earnings=1
        self.wage_region='Auto'
        self.repair_certificate=False
        self.open_mode=os.getenv('POCKET_OPEN_MODE')=='1'
        self.gear=set()
        self.active=set()
        self.garage={}
        self.bays=Bays()
        self.gardens={}
        self.frontages={}
        self.waypoint=None
        self.mission=None
        self.warning=''

    def load(self,view,path):
        self.path=path
        try:
            data=json.loads(path.read_text())
            if not isinstance(data,dict):raise ValueError
            edits=world_edits.decode(data.get("edits","W1"))
            frontages=yard_state.decode(data.get("frontages",{}))
            circle=Circle(data.get("circle"))
            fieldbook=Fieldbook(data.get("fieldbook"))
            journal=Journal(data.get("expeditions"))
            household=domestic.Household(data.get("household"))
            numbers=[data[k] for k in ('wallet','policy','claims','profit')]
            if any(type(n)!=int or n<0 for n in numbers) or data['policy']>3:raise ValueError
            built={site(row) for row in data['built']}
            work={Callout(*site(row[:3]),row[3]) for row in data['work']}
            if any(type(w.vault)!=bool for w in work):raise ValueError
            earnings=data.get('earnings',1)
            region=data.get('wage_region','Auto')
            if earnings not in MULTIPLIERS or region not in FLOORS:raise ValueError
            project=Project(**data['project']) if data['project'] is not None else None
            if project:
                if project.floor not in FLOORS.values() or project.multiplier not in MULTIPLIERS:raise ValueError
                if any(type(b)!=bool for b in (project.crew,project.loss,project.owner)):raise ValueError
                if project.trade!='' and project.trade not in TRADES:raise ValueError
                project.client,project.depot=site(project.client),site(project.depot)
                if (project.client in built or type(project.stage)!=int or not 0<=project.stage<=3
                        or not 0<=project.remaining<=60):raise ValueError
            certificate=data.get('repair_certificate',False)
            if type(certificate) is not bool:raise ValueError
            gear=set(data['gear'])
            garage=data['garage']
            bays=Bays(data.get('bays'),data.get('homes'),data.get('order'))
            if type(data['owner'])!=bool or not gear.issubset(field_missions.GEAR):raise ValueError
            if not isinstance(garage,dict):raise ValueError
            for key,(paint,tuned) in garage.items():
                if not key.isdigit() or type(paint)!=int or not 0<=paint<10 or type(tuned)!=bool:raise ValueError
        except FileNotFoundError:return
        except (OSError,ValueError,KeyError,IndexError,TypeError,OverflowError):
            self.path=None
            self.warning='Cannot read career · saving disabled'
            return
        view.wallet,self.policy,self.claims,self.profit=numbers
        self.earnings,self.wage_region=earnings,region
        self.repair_certificate=certificate
        self.frontages=frontages
        self.edits=edits
        self.circle=circle
        self.fieldbook=fieldbook
        if fieldbook.friend>=0:circle.invite(fieldbook.friend)
        self.journal=journal
        journal.resume(view)
        self.household=household
        self.edition+=1
        self.bays=bays
        self.owner,self.gear,self.garage=data['owner'],gear,garage
        self.built,self.project,view.completed_work=built,project,work

    def save(self,view):
        self.bays.sync(view)
        if not self.path:return
        data=dict(fieldbook=self.fieldbook.record(),expeditions=self.journal.record(),earnings=self.earnings,wage_region=self.wage_region,repair_certificate=self.repair_certificate,circle=self.circle.record(),household=self.household.record(),edits=world_edits.encode(self.edits),wallet=view.wallet,policy=self.policy,claims=self.claims,owner=self.owner,
                  frontages={k:astuple(s) for k,s in self.frontages.items()},
                  profit=self.profit,garage=self.garage,bays=self.bays.records(),homes=self.bays.homes,
                  order=asdict(self.bays.order) if self.bays.order else None,gear=sorted(self.gear),
                  built=sorted(self.built),project=asdict(self.project) if self.project else None,
                  work=sorted((w.name,w.x,w.z,w.vault) for w in view.completed_work))
        try:
            with tempfile.TemporaryDirectory(dir=self.path.parent) as tmp:
                file=Path(tmp)/'career.json'
                file.write_text(json.dumps(data,allow_nan=False))
                file.replace(self.path)
            self.warning=''
        except OSError:self.warning='Career save failed · check storage'

    @property
    def target(self):
        if self.project:return self.project.target
        if self.mission:return self.mission.target

    @property
    def title(self):
        return self.project.action if self.project else self.mission.title

    @property
    def pay(self):return self.project.pay if self.project else self.mission.pay

    def restore(self,car):
        saved=self.garage.get(str(car.actor_kind))
        if saved and car.taken_paint is None:car.paint,car.tuned=saved

    def price(self,car,action):
        if self.open_mode:return 0
        return {'repair':math.ceil(max(0.,min(1.,car.damage))*2500),'paint':500,
                'tune':350 if car.tuned else 3200}.get(action,0)

    def service_options(self,car):
        for action,title in (('repair','Repair'),('paint','Paint'),('tune','Stock' if car.tuned else 'Tune')):
            yield action,f'{title} ${self.price(car,action)}'

    def service(self,view,action):
        car=view.road
        if not car.at_shop() or action not in ('repair','paint','tune'):return car.shop_action(action)
        cost=self.price(car,action)
        if cost>view.wallet:return f'Need ${cost} · wallet ${view.wallet}'
        message=car.shop_action(action)
        view.wallet-=cost
        if action!='repair' and car.taken_paint is None:self.garage[str(car.actor_kind)]=[car.paint,car.tuned]
        self.save(view)
        return f'{message} · paid ${cost}'

    def bids(self,view):
        here=view.camera[:2]
        locations={(d.name,d.x,d.z):d.kind for d in getattr(view.neighborhood,'doors',())}
        doors=list(locations)
        doors.sort(key=lambda d:math.dist(here,d[1:]))
        # Stage material drops at other mapped entrances. No building edits.
        wrecks=[(b.x,b.z) for b in view.traffic.wrecks.values()]
        choices={}
        for client in doors:
            if client in self.built:continue
            loss=any(math.dist(client[1:],p)<45 for p in wrecks)
            trade=locations[client] if not loss and locations[client] in TRADES else ''
            category=trade or loss
            if category in choices:continue
            nearby=[d for d in doors if 35<=math.dist(client[1:],d[1:])<=450]
            if not nearby:continue
            suppliers=('garage','dealer') if trade in ('garage','dealer') else ('hardware','garden')
            depot=next((d for d in nearby if locations[d] in suppliers),nearby[0]) if trade else nearby[0]
            choices[category]=Project(client,depot,loss,self.owner,trade=trade,
                                      floor=FLOORS[wage_region(view,client[1:])],multiplier=self.earnings)
            if len(choices)==2+len(TRADES):break
        return sorted(choices.values(),key=lambda job:(not job.loss,-job.pay))

    def tick(self,elapsed):
        p=self.project
        if p and p.remaining>0:p.remaining=max(0.,p.remaining-max(0.,elapsed))

    def work(self,view,crew=False,kit=None):
        p=self.project
        if not p:return 'No active assignment'
        if view.road:return 'Park and get out first'
        if math.dist(view.camera[:2],self.target[1:])>6:return 'Walk to the marked entrance'
        if p.remaining>0:return 'Resume to let work finish'
        if p.trade and p.stage==1 and kit!=TRADES[p.trade][1]:return 'Check the work order · '+p.scope
        if p.stage==3:
            self.built.add(p.client)
            self.profit+=p.pay
            view.wallet+=p.pay
            self.project=None
            return f'Paid ${p.gross} less ${p.expenses} · +${p.pay}'
        if crew:
            if not p.owner or p.stage:return 'Crew unavailable'
            p.crew=True
            p.stage=3
            p.remaining=10. if len(self.built)>=3 else 20.
        else:
            p.stage+=1
            if p.stage==3:p.remaining=8.
        return p.action

    @property
    def deductible(self):return 200

    def claim(self,view):
        car=view.road
        if not self.policy:return 'No roadside coverage'
        if not car or car.taken_paint is not None:return 'Use your own vehicle'
        if abs(car.speed)>.2:return 'Stop before requesting service'
        if car.damage<.15:return 'Coverage starts at 15% damage'
        if view.wallet<self.deductible:return 'Need funds for the deductible'
        view.wallet-=self.deductible
        self.claims+=1
        self.policy-=1
        car.damage=car.slip=car.spin=0.
        return f'Repaired · ${self.deductible} paid · {self.policy} left'

    def actors(self,x,z,ground,room=None):
        from pnw.market_life import shopper
        if self.mission:yield from self.mission.actors(x,z,ground,room)
        for a,b in self.gardens:
            if math.hypot(a-x,b-z)<55:yield 73,a,ground(a,b)+.4,b,0,3,0
        p=self.project
        if p and p.stage==3:
            _,u,v=p.client
            if math.hypot(x-u,z-v)<70:
                yield (0,u,ground(u,v),v,math.degrees(math.atan2(x-u,z-v)),12.5,shopper(p.company,3))


class Office:
    """Snapshot the bids and displayed prices while the world is paused."""
    pages=('Career','Construction','Insurance','Missions','Equipment','Garage','Vehicle bay','Car lot','Buy vehicle')

    def __init__(self,view):
        self.view=view
        self.c=view.career
        self.offers=[]
        self.missions={}
        self.note=''

    def busy(self):
        v=self.view
        return v.work_order or v.food_order or v.sale or self.c.target or self.c.household.order>=0

    def route(self):
        v=self.view
        if self.c.mission and not (self.c.mission.stops or self.c.mission.dinner or self.c.mission.route):return None
        if self.c.target:return self.c.target
        if v.work_order:return v.work_order.name,v.work_order.x,v.work_order.z
        return v.food_order

    def rows(self,page):
        c=self.c
        if page=='Career':
            region=wage_region(self.view)
            rows=['Garage','Construction','Insurance','Equipment',
                  f'Job earnings ×{c.earnings:g}',f'Wage floor · {c.wage_region}'+
                  (f' · ${FLOORS[region]/100:.2f}/h' if FLOORS[region] else ' · BLS')]
            if self.view.road and self.route():rows.append('Navigate to assignment')
        elif page=='Garage':
            rows=[]
            if self.view.road:
                if self.view.road.at_shop():
                    rows=[label for _,label in c.service_options(self.view.road)]
                else:rows=['Find auto shop']
            rows.extend(c.bays.rows(self.view))
            rows.extend(('Find vehicle licensing','Car lot','Find driver licensing'))
            if c.waypoint:rows.append('Clear marker')
        elif page=='Car lot':
            rows=['Find car lot']
            if not c.bays.order:
                rows.extend(f'{paint_name(car)} {car.model}    ${price}' for car,price in inventory())
        elif page=='Buy vehicle':
            car,price=list(inventory())[self.choice]
            rows=[f'Buy {car.model} for ${price}']
        elif page=='Vehicle bay':
            action,_=c.bays.prepare(self.view,self.bay)
            rows=[action] if action else []
        elif page=='Construction':
            if c.project:
                p=c.project
                rows=['Pick up '+kit for _,kit,_ in TRADES.values()] if p.trade and p.stage==1 else [p.action]
                if p.owner and not p.stage:rows.append(f'Send crew instead   -${p.labor.pay}')
                rows.append('Cancel project')
            else:
                rows=[f'{p.company}   +${p.pay}   {p.client[0]}' for p in self.offers]
                if not c.owner and c.built:rows.append('Register firm   $4500')
        elif page=='Insurance':
            rows=[f'File claim   ${c.deductible}'] if c.policy else ['Roadside · 1 claim   $400','Fleet · 3 claims   $900']
        elif page=='Equipment':
            rows=[]
            for name,price in field_missions.GEAR.items():
                status=('On' if name in c.active else 'Off') if name in c.gear else f'Buy ${price}'
                rows.append(name+'   '+status)
        elif c.mission:
            rows=['Continue mission','Abandon mission']
            if c.mission.name=='Hold the line':rows.insert(1,'Partner · switch flank')
        else:rows=list(self.missions)
        return (*rows,'Back')

    def bay_index(self,index):
        car=self.view.road
        return index-(3 if car.at_shop() else 1) if car else index

    def footer(self,page,index):
        c=self.c
        v=self.view
        lines=[('Open' if c.open_mode else 'Career')+f'    Wallet ${v.wallet}']
        if page=='Construction':
            p=c.project or (self.offers[index] if index<len(self.offers) else None)
            if p:
                lines.extend((p.scope+' · '+p.company,f'Invoice ${p.gross}   Costs ${p.expenses}   Net ${p.pay}',
                              p.action+' · '+p.target[0],p.labor.label()+' · On foot within 6 m'))
            elif self.busy():lines.append('Finish your active job first')
            elif not self.offers:lines.append('Look for a district with more shops')
            lines.append('Owners get bigger bids and can send crews' if c.built else 'Complete a project to start your firm')
        elif page=='Insurance':
            lines.extend((f'Claims left {c.policy}   Used {c.claims}',
                          'Stopped vehicle · at least 15% damage',
                          f'Instant roadside repair · ${c.deductible} deductible'))
        elif page in ('Garage','Vehicle bay','Car lot','Buy vehicle'):
            if page=='Vehicle bay':lines.append(c.bays.prepare(v,self.bay)[1])
            elif c.bays.order:lines.append('Title pending · '+c.bays.order.model+' · visit licensing')
            else:lines.append('Empty bay · register at vehicle licensing')
            if v.road:
                lines.append(f'Driving · {paint_name(v.road)}   Damage {v.road.damage:.0%}   '+('Street' if v.road.tuned else 'Factory'))
            bay=self.bay if page=='Vehicle bay' else self.bay_index(index)
            if 0<=bay<c.bays.count and c.bays.cars[bay]:
                if c.bays.homes[bay]:lines.append('Pickup · '+c.bays.homes[bay][0])
                car=c.bays.cars[bay]
                lines.append(f'Bay {bay+1} · Fuel {car.fuel:.0%}   Damage {car.damage:.0%}   '+('Street' if car.tuned else 'Factory'))
        elif page=='Equipment':
            lines.extend(('Motion sensor · detect approaching runners','Night vision · low-light boost on foot',
                          'Scout · fly on foot · D-pad or Q/E altitude','Select owned gear to toggle it'))
        elif page=='Missions':
            selected=list(self.missions.values())[index] if 0<=index<len(self.missions) else None
            if c.mission:lines.extend((c.mission.name,c.mission.title))
            elif self.busy():lines.append('Finish your current job first')
            elif getattr(selected,'name',None)=='Restore power':
                if selected.available(v):
                    lines.extend((f'{selected.event.circuit.buildings} buildings affected',
                                  'Meet crew · '+selected.stops[1].action.lower()+' · return',
                                  'Use Action or E at each outdoor marker'))
                else:lines.append('Dispatch closed')
            elif selected=='Neighbor meal':
                lines.extend(('Collect the starred groceries','Cook in the kitchen · follow the handoff'))
            elif selected in ('Moving day','Home inspection'):
                lines.append('Start on foot by a split-entry house')
                if selected=='Moving day':
                    lines.extend(('Carry three boxes from the porch','Pause 1.5 s to pick up or unpack'))
                else:lines.append('Face each fixture for 1.5 seconds')
            elif isinstance(selected,block_jobs.Round) and hasattr(selected,'request'):
                lines.extend((selected.employer.name,selected.first,'Look at equipment · Action or E'))
            elif isinstance(selected,block_jobs.Round) and hasattr(selected,'activities'):
                lines.extend(('Simulated desk shift · 30 s on site',selected.employer.name,' / '.join(selected.activities)))
            elif isinstance(selected,block_jobs.Round) and hasattr(selected,'benefit'):
                first=selected.stops[0]
                lines.extend((f'{first.action} · {round(math.dist(v.camera[:2],first.point))} m',
                              'Face marker · Action or E · stay close',selected.benefit))
            elif isinstance(selected,block_jobs.Round):
                first=selected.stops[0]
                lines.extend((f'{first.destination()} · {round(math.dist(v.camera[:2],first.point))} m',
                              'Start on foot · '+first.action,'Use Action or E at the marker'))
            elif isinstance(selected,Callout):
                lines.extend((selected.name,'Enter the bank and use the counter'))
            elif selected in field_missions.CONVOYS:
                lines.extend(('Follow moving traffic in your car',
                              'Stay 5–110 m behind '+('one vehicle' if selected=='Courier escort' else 'two vehicles')))
            elif selected in field_missions.RUNS:
                lines.extend(('Enter a car and visit three stops','Park for two seconds at each marker'))
            elif selected=='Blackout':
                lines.extend(('Choose Night and approach on foot','Face three marked lights or poles for 2 s each'))
            elif selected=='Relay recovery':
                lines.extend(('Start near a walking path','Face each relay for 2 s on foot or by drone'))
            elif selected=='Lost operator':
                lines.extend(('Start near a walking path','Walk within 6 m of the operator'))
            elif selected=='Hold the line':
                lines.extend(('Reach the command post on foot','Move within 3 m of incoming runners'))
            if selected and not c.mission and not self.busy():
                labor=field_missions.LABOR.get(selected) if isinstance(selected,str) else getattr(selected,'labor',None)
                if labor and isinstance(selected,str):labor=labor.quote(v)
                if labor:lines.append(labor.label())
        else:lines.append(f'Projects {len(c.built)}   Net ${c.profit}   Claims left {c.policy}')
        if page=='Career':
            if c.open_mode:lines.append('Open · All shift levels available')
            elif c.repair_certificate:lines.append('Certified · Warehouse equipment repair')
            else:lines.append('Learn repair at a school or parcel depot')
        return (c.warning or self.note,*lines) if c.warning or self.note else lines

    def refresh(self):
        self.offers=[] if self.busy() else self.c.bids(self.view)

    def directions(self,menu,site):
        v=self.view
        if not site:
            self.note='No mapped site nearby'
            return
        if town.present(v,site):
            self.note='Here · '+site[0]
            return
        name=site[0]
        x,z=town.curb(site)
        self.c.waypoint=(name,x,z)
        if v.road:menu.choose_destination((x,z,name))
        else:v.resume_game()

    def activate(self,menu,label):
        c=self.c
        v=self.view
        i=menu.selected
        menu.selected=0
        self.note=''
        if label=='Back':
            if menu.page in ('Vehicle bay','Car lot'):menu.page='Garage'
            elif menu.page=='Buy vehicle':menu.page='Car lot'
            else:menu.page='Paused' if menu.page in ('Career','Missions') else 'Career'
            return
        if label in self.pages:
            menu.page=label
            if label=='Construction':self.refresh()
            if label=='Missions':self.missions={} if self.busy() else field_missions.offers(v)
            return
        if label.startswith(('Job earnings ×','Wage floor ·')):
            if self.busy() or v.scanner.link:
                self.note='Finish your assignment before changing pay'
            elif label.startswith('Job earnings'):
                c.earnings=MULTIPLIERS[(MULTIPLIERS.index(c.earnings)+1)%len(MULTIPLIERS)]
            else:
                regions=tuple(FLOORS)
                c.wage_region=regions[(regions.index(c.wage_region)+1)%len(regions)]
            menu.selected=i
            c.save(v)
            return
        if label=='Navigate to assignment':
            name,x,z=self.route()
            menu.choose_destination((x,z,name))
            return
        if menu.page=='Missions':
            if label=='Partner · switch flank':
                c.mission.cover=60-c.mission.cover
                v.resume_game()
                return
            if label=='Abandon mission':
                c.mission.finish(v,False)
                self.missions=field_missions.offers(v)
                return
            if label!='Continue mission':
                mission=self.missions[label]
                if isinstance(mission,Callout):
                    v.photo_hint=accept(v,label,self.missions)
                    v.hint_until=v.age+4
                else:self.note=field_missions.start(v,mission)
            if not self.note:v.resume_game()
            return
        if menu.page in ('Garage','Car lot','Buy vehicle','Vehicle bay'):
            here=(v.road.x,v.road.z) if v.road else v.camera[:2]
            find={'Find vehicle licensing':'dmv','Find car lot':'dealer','Find driver licensing':'driver'}
            if label in find:
                self.directions(menu,town.nearest(find[label],here))
                return
            if label=='Clear marker':
                c.waypoint=None
                return
        if menu.page=='Car lot':
            self.choice=i-1
            menu.page='Buy vehicle'
            return
        if menu.page=='Buy vehicle':
            self.note=buy(v,self.choice)
            menu.page='Garage'
            return
        if menu.page=='Vehicle bay':
            driving=bool(v.road)
            self.note=c.bays.confirm(v,self.bay)
            menu.page='Garage'
            if driving!=bool(v.road):v.resume_game()
            return
        if menu.page=='Garage':
            if self.bay_index(i)>=0:
                self.bay=self.bay_index(i)
                action,message=c.bays.prepare(v,self.bay)
                if action:menu.page='Vehicle bay'
                elif message.startswith('Visit '):
                    target=c.bays.homes[self.bay] or town.nearest('garage' if c.bays.cars[self.bay] else 'dmv',here)
                    self.directions(menu,target)
                else:self.note=message
                return
            self.note=c.service(v,'shop' if label=='Find auto shop' else ('repair','paint','tune')[i])
            if label=='Find auto shop':
                v.photo_hint=self.note
                v.hint_until=v.age+4
                v.resume_game()
            return
        if menu.page=='Equipment':
            name,price=list(field_missions.GEAR.items())[i]
            if name not in c.gear:
                if v.wallet<price:
                    self.note='Insufficient funds'
                    return
                v.wallet-=price
                c.gear.add(name)
            if name=='Scout drone':self.note=v.toggle_scout()
            else:c.active.symmetric_difference_update({name})
            menu.selected=i
        elif label=='Register firm   $4500':
            if v.wallet<4500:self.note='Insufficient funds'
            else:
                v.wallet-=4500
                c.owner=True
                self.note='Firm registered · crew available'
        elif label=='Cancel project':c.project=None
        elif menu.page=='Construction':
            if c.project:self.note=c.work(v,label.startswith('Send crew'),label.removeprefix('Pick up '))
            elif not self.busy():c.project=self.offers[i]
        elif menu.page=='Insurance':
            if c.policy:self.note=c.claim(v)
            else:
                cost=(400,900)[i]
                if v.wallet<cost:self.note='Insufficient funds'
                elif not v.road or v.road.taken_paint is not None:self.note='Enter your vehicle to enroll'
                elif v.road.damage>=.15:self.note='Repair existing damage before enrollment'
                else:
                    c.policy=(1,3)[i]
                    v.wallet-=cost
                    self.note='Roadside cover active'
        c.save(v)
        if menu.page=='Construction':
            self.refresh()
            if c.project and not self.note:
                v.photo_hint=c.title+' · '+c.target[0]
                v.hint_until=v.age+4
                v.resume_game()
