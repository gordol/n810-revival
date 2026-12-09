"""Read the geometry and estimated driving speeds of an offline itinerary."""
import json
import math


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
        return cls(trip['destination'], trip['points'], rate)

    def __init__(self, name, geometry, rate):
        self.name = name
        self.rate = trip_rate(rate)
        samples = []
        for t, x, z in geometry:
            if not all(math.isfinite(v) for v in (t, x, z)) or (samples and t < samples[-1][0]):
                raise ValueError('Invalid road trip geometry or timing')
            if samples and t == samples[-1][0]:
                samples[-1] = (t, x, z)
            else:
                samples.append((t, x, z))
        if len(samples) < 2 or samples[0][0] != 0:
            raise ValueError('Road trip needs a timed route starting at zero')
        points = [samples[0][1:]]
        limits = []
        for (begin, x, z), (end, u, v) in zip(samples, samples[1:]):
            if (x, z) == (u, v):
                continue
            points.append((u, v))
            # Leave a small margin for overtaking. Traffic, corners and the
            # vehicle still constrain the physical speed on each step.
            limits.append(1.08 * math.hypot(u-x, v-z) / (end-begin))
        if not limits:
            raise ValueError('Road trip needs two distinct road points')
        self.route = tuple(points)
        self.limits = tuple(limits)
