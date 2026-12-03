"""Controlled scenery-worker load for the flight profiler."""
import multiprocessing
import threading
import time


def build_scenery(stop,ready):
    from pnw.elevation import Elevation
    from pnw.outings import build_world
    from pnw.regional_scenery import FlightTileCache,Neighborhood
    from pnw.seattle_places import BridgeRoads
    from pnw.terrain import location

    field=build_world('seaplane')[0]
    ground=Elevation(field)
    bridges=BridgeRoads(ground)
    x,z=location('sound',47.618,-122.337)
    Neighborhood.prepare_drive(x,z,ground,field,bridges,True,None,FlightTileCache())
    cache=FlightTileCache()
    ready.set()
    i=0
    while not stop.is_set():
        Neighborhood.prepare_drive(x+(i%6)*512,z,ground,field,bridges,True,None,cache)
        i+=1


class WorkerComparison:
    # Reverse the second pass to reduce bias from cache and temperature changes.
    modes=('idle','thread','process','process','thread','idle')
    warmup=100
    block=70
    frame_count=warmup+block*len(modes)

    def __init__(self):
        self.worker=None
        self.stop=None
        self.windows=[]

    def close(self):
        if self.worker is not None:
            self.stop.set()
            self.worker.join(60)
            if self.worker.is_alive():raise RuntimeError('Scenery worker did not stop')
            if getattr(self.worker,'exitcode',0):raise RuntimeError('Scenery subprocess failed')
            self.worker=None

    def begin_frame(self,index):
        if index<self.warmup or (index-self.warmup)%self.block:return
        self.close()
        mode=self.modes[(index-self.warmup)//self.block]
        if mode!='idle':
            ctx=multiprocessing.get_context('spawn') if mode=='process' else threading
            self.stop=ctx.Event()
            ready=ctx.Event()
            factory=ctx.Process if mode=='process' else ctx.Thread
            self.worker=factory(target=build_scenery,args=(self.stop,ready),daemon=True)
            self.worker.start()
            deadline=time.monotonic()+120
            while not ready.wait(.1):
                if not self.worker.is_alive() or time.monotonic()>deadline:
                    raise RuntimeError('Scenery worker failed to warm up')
        self.windows.append(dict(mode=mode,starts=[],states=set()))

    def record(self,index,start,state,slots):
        if index<self.warmup:return
        if self.worker and not self.worker.is_alive():raise RuntimeError('Scenery worker stopped during measurement')
        window=self.windows[-1]
        window['starts'].append(start)
        window['states'].add((state,tuple(sorted(slots))))

    def summary(self,distribution):
        results=[]
        for window in self.windows:
            starts=window['starts'][5:]
            intervals=[b-a for a,b in zip(starts,starts[1:])]
            results.append(dict(mode=window['mode'],intervals=len(intervals),fps=round(len(intervals)/sum(intervals),2),
                                scenery_states=len(window['states']),interval_ms=distribution(intervals)))
        return results
