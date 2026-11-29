"""Pure dead-reckoning step: advance a position by course and speed over time."""
from geographiclib.geodesic import Geodesic

GEODESIC = Geodesic(6378245, 1/298.3)
KNOT = 0.514444


def advance(lat, lon, cog, sog_knots, seconds):
    if cog is None or sog_knots is None or sog_knots <= 0 or seconds <= 0:
        return lat, lon
    distance = sog_knots*KNOT*seconds
    result = GEODESIC.Direct(lat, lon, cog, distance)
    return result['lat2'], result['lon2']
