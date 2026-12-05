"""Local horizontal RMS for two independent LP errors, in the model datum."""
import math
from .geometry import SK42_GEODESIC, number


def calculate(model, lat, lon, sigma=.1):
    lat, lon, sigma = number(lat), number(lon), number(sigma)
    if not -90 <= lat <= 90 or not -180 <= lon <= 180 or sigma < 0:
        raise ValueError('Проверьте координаты и СКО ЛП.')
    rays = [SK42_GEODESIC.Inverse(lat, lon, model[key]['lat'], model[key]['lon'])
            for key in ('master', 'slave1', 'slave2')]
    if any(ray['s12'] < .001 for ray in rays):
        raise ValueError('Точка совпадает со станцией; СКП не определена.')
    az = [math.radians(ray['azi1']) for ray in rays]
    (a,b),(c,d) = [(math.cos(az[0])-math.cos(v),math.sin(az[0])-math.sin(v)) for v in az[1:]]
    det = a*d-b*c
    g1,g2 = math.hypot(a,b),math.hypot(c,d)
    if g1 < 1e-12 or g2 < 1e-12 or abs(det)/(g1*g2) < 1e-12:
        raise ValueError('Геометрия вырождена: конечную СКП получить нельзя.')
    factor = math.hypot(g1,g2)/abs(det)
    rms = sigma*number(model['speed'])*factor
    if not math.isfinite(rms):raise ValueError('СКП не является конечным числом.')
    return {'factor':factor,'sigma_lp':sigma,'rms':rms,'radius2':2*rms,'diameter2':4*rms}
