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

    def __init__(self,cell):
        self.worker=None
        self.stop=None
        self.cell=cell
        self.windows=[]
        self.scene=None
        self.ready=None
        self.deadline=None
        self.transition_at=None
        self.first_resident_frame=None
        self.done=False

    def close(self):
        if self.worker is not None:
            self.stop.set()
            self.worker.join(60)
            if self.worker.is_alive():raise RuntimeError('Scenery worker did not stop')
            if getattr(self.worker,'exitcode',0):raise RuntimeError('Scenery subprocess failed')
            self.worker=None

    def record(self,index,start,state,slots):
        # Wait for the foreground loader to publish this camera's city geometry.
        # A stable empty scene would make every worker look artificially fast.
        identity=(state,frozenset(slots))
        if self.scene is None:
            if not (slots and state and state[0]==self.cell):
                if self.deadline is None:self.deadline=start+120
                if start>=self.deadline:
                    raise RuntimeError(f'No resident scenery at comparison cell {self.cell}. Check POCKET_REGION_SCENERY.')
                return
            self.scene=identity
            self.first_resident_frame=index+1
        elif self.scene!=identity:
            raise RuntimeError('Foreground scenery changed during fixed-camera comparison')
        if index<self.warmup:return

        if not self.windows or len(self.windows[-1]['starts'])==self.block:
            mode=self.modes[len(self.windows)]
            if not self.switch_ready(mode,start):return
            self.windows.append(dict(mode=mode,starts=[]))
            self.transition_at=None
        if self.worker and not self.worker.is_alive():raise RuntimeError('Scenery worker stopped during measurement')
        self.windows[-1]['starts'].append(start)
        self.done=len(self.windows)==len(self.modes) and len(self.windows[-1]['starts'])==self.block

    def switch_ready(self,mode,start):
        # Poll between draws so teardown and the next worker's first build
        # do not freeze the viewport. Only steady draws enter the timing.
        if self.transition_at is None:
            self.transition_at=start
            if self.worker:self.stop.set()
        if self.worker and self.stop.is_set():
            if self.worker.is_alive():
                if start-self.transition_at>60:raise RuntimeError('Scenery worker did not stop')
                return
            self.close()
        if mode!='idle':
            if self.worker is None:
                ctx=multiprocessing.get_context('spawn') if mode=='process' else threading
                self.stop, self.ready=ctx.Event(),ctx.Event()
                factory=ctx.Process if mode=='process' else ctx.Thread
                self.worker=factory(target=build_scenery,args=(self.stop,self.ready),daemon=True)
                self.worker.start()
                self.deadline=start+120
            if not self.ready.is_set():
                if not self.worker.is_alive() or start>=self.deadline:raise RuntimeError('Scenery worker failed to warm up')
                return
        return True

    def summary(self,distribution):
        results=[]
        for window in self.windows:
            starts=window['starts'][5:]
            intervals=[b-a for a,b in zip(starts,starts[1:])]
            results.append(dict(mode=window['mode'],intervals=len(intervals),fps=round(len(intervals)/sum(intervals),2),
                                scenery_states=1,resident_city_tiles=len(self.scene[1]),interval_ms=distribution(intervals)))
        return results
