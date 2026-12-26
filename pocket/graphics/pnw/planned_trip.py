"""Read the geometry and estimated driving speeds of an offline itinerary."""
import json
import math


PASSING_MARGIN = 1.08
TRIP_RATES = (.5, 1., 2., 4., 12., 30.)


def trip_rate(value):
    rate = float(value)
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError('Trip rate must be a positive finite number')
    return rate


class PlannedTrip:
    @classmethod
    def read(cls, path, rate):
        trip = json.loads(path.read_text())
        return cls(trip['destination'], trip['points'], rate, trip.get('crossings', ()))

    def __init__(self, name, geometry, rate, crossings=()):
        self.name = name
        self.rate = trip_rate(rate)
        samples = []
        indices = []
        for t, x, z in geometry:
            if not all(math.isfinite(v) for v in (t, x, z)) or (samples and t < samples[-1][0]):
                raise ValueError('Invalid road trip geometry or timing')
            if samples and t == samples[-1][0]:
                samples[-1] = (t, x, z)
            else:
                samples.append((t, x, z))
            indices.append(len(samples)-1)
        if len(samples) < 2 or samples[0][0] != 0:
            raise ValueError('Road trip needs a timed route starting at zero')
        points = [samples[0][1:]]
        limits = []
        stations = [0]
        for (begin, x, z), (end, u, v) in zip(samples, samples[1:]):
            if (x, z) == (u, v):
                stations.append(len(points)-1)
                continue
            stations.append(len(points))
            points.append((u, v))
            # Leave a small margin for overtaking. Traffic, corners and the
            # vehicle still constrain the physical speed on each step.
            limits.append(PASSING_MARGIN * math.hypot(u-x, v-z) / (end-begin))
        if not limits:
            raise ValueError('Road trip needs two distinct road points')
        self.route = tuple(points)
        self.limits = tuple(limits)

        self.crossings = {}
        self.slips = {}
        for start, end in crossings:
            if not 0 <= start < end < len(indices):
                raise ValueError("Invalid ferry segment")
            first, last = stations[indices[start]], stations[indices[end]]
            if first < last:
                self.crossings[first] = (last, samples[indices[end]][0]-samples[indices[start]][0])
                self._slip(first, -1)
                self._slip(last, 1)

        # Older scenery packs omit ramp speeds. Match only directed highway
        # segments, allowing for the pack's decimetre rounding. Never infer a
        # speed for the adjoining surface road or the opposing carriageway.
        self.fast_edges = {}
        for a,b,limit in zip(self.route,self.route[1:],self.limits):
            pace = limit/PASSING_MARGIN
            if 20 <= pace <= 40 and math.dist(a,b) >= 4:
                for i in range(math.floor(a[0]-.25),math.floor(a[0]+.25)+1):
                    for j in range(math.floor(a[1]-.25),math.floor(a[1]+.25)+1):
                        self.fast_edges.setdefault((i,j),[]).append((a,b,pace))

    def traffic_pace(self, span, end):
        x,z=span[0],span[1]
        edges=self.fast_edges.get((math.floor(x),math.floor(z)))
        if not edges:return None
        length=end-span[4]
        u,v=x+span[2]*length,z+span[3]*length
        for a,b,pace in edges:
            if math.hypot(a[0]-x,a[1]-z)<.25 and math.hypot(b[0]-u,b[1]-v)<.25:
                return pace
        return None

    def _slip(self, dock, step):
        # Follow just the straight terminal apron. A turn into the queue
        # or a road farther inland must still obey normal street collisions.
        end = dock
        x, z = self.route[dock]
        while 0 <= end+step < len(self.route):
            u, v = self.route[end+step]
            length = math.hypot(u-x, v-z)
            if not 0 < length <= 60: break
            if any(abs((a-x)*(v-z)-(b-z)*(u-x)) > 2*length
                   for a,b in self.route[min(dock,end):max(dock,end)+1]): break
            end += step
        for leg in range(min(dock,end), max(dock,end)):
            self.slips[leg] = (self.route[end], (x,z), step>0)

    def loading_bridge(self, leg, terrain):
        from pnw.ferries import VehicleSlip
        shore, dock, unloading = self.slips[leg]
        dx, dz = dock[0]-shore[0], dock[1]-shore[1]
        return VehicleSlip(None, int(unloading), shore, max(2.3, terrain(*shore)+.1),
                           math.atan2(dx,dz), math.hypot(dx,dz), unloading)


class CarFerry:
    """Carry the parked vehicle along an explicitly routed ferry maneuver."""
    def __init__(self, trip, first):
        from pnw.ferries import Sailing, SERVICES
        self.last, self.duration = trip.crossings[first]
        path = trip.route[first:self.last+1]
        # Match the ship class in either direction. The itinerary owns the
        # actual slip positions and crossing time, including unlisted ports.
        service = next((s for s in SERVICES.values() if not s.fast and
                        any(math.dist(path[0],s.path[i])<250 and math.dist(path[-1],s.path[j])<250
                            for i,j in ((0,-1),(-1,0)))), None)
        self.ship = Sailing('Car ferry', service.ports if service else (), False, path)
        self.elapsed = 0.

    def advance(self, road, seconds):
        from pnw.ferries import DOCK_TIME
        self.elapsed = min(self.duration, self.elapsed+seconds)
        time = DOCK_TIME+self.ship.crossing*self.elapsed/self.duration
        road.x, road.z, heading, _, _ = self.ship.pose(time)
        road.speed = road.slip = road.spin = road.steer = 0.
        road.suspension = road.suspension_rate = road.body_roll = 0.
        pilot = road.autopilot
        # The double-ended ferry unloads straight ahead. Resume the same
        # itinerary on the first land segment, without guessing the nearest road.
        if self.elapsed >= self.duration:
            pilot.leg = min(self.last, len(pilot.route)-2)
            if self.last < len(pilot.route)-1:
                x, z = pilot.route[self.last+1]
                heading = math.atan2(x-road.x, z-road.z)
            pilot.lane_offset = pilot.lane_target = 0.
            pilot.lane_check = 0.
            pilot.pass_section = None
            pilot.passing = False
            road.crossing = None
        road.heading = road.chase_heading = heading
        bridges = road.bridge_roads
        if bridges:
            bridges.deck = None
            bridges.last_position = (road.x,road.z)
            bridges.last_height = 2.3
        return road.x, road.z, heading, .045
