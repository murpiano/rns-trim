"""Reference RNP from GNSS, using the formula in the supplied workbook."""
from geographiclib.geodesic import Geodesic
import math

SK42_GEODESIC = Geodesic(6378245, 1/298.3)

# Synthetic demonstration geometry; configure an actual system before use.
DEFAULT_MODEL = {
    'crs':'EPSG:4284', 'gnss_datum':'wgs84', 'rns_datum':'sk42',
    'datum_operation':'epsg5044', 'ellipsoid': 'krasovsky', 'speed': 299.53,
    'system_name':'РНС', 'rns_coordinate_format':'dd',
    'station_names': {'master':'ВЩ', 'slave1':'ВМ1', 'slave2':'ВМ2'},
    'master': {'lat': 58.0, 'lon': 25.0},
    'slave1': {'lat': 61.0, 'lon': 30.0},
    'slave2': {'lat': 55.0, 'lon': 20.0},
    'base1': 1000.0, 'base2': 1200.0,
    'delay1': 10.0, 'delay2': 10.0,
}


def number(value):
    value = float(str(value).replace(',', '.'))
    if not math.isfinite(value):
        raise ValueError('Требуется конечное число.')
    return value


def validate_model(model):
    if model.get('ellipsoid') not in ('krasovsky', 'wgs84'):
        raise ValueError('Выберите эллипсоид.')
    if not isinstance(model.get('system_name','РНС'),str) or len(model.get('system_name','РНС'))>80:
        raise ValueError('Укажите название системы РНС до 80 символов.')
    if not isinstance(model.get('description',''),str) or len(model.get('description',''))>2000:
        raise ValueError('Описание системы РНС слишком длинное.')
    if model.get('rns_coordinate_format','dd') not in ('dd','dm','dms'):
        raise ValueError('Выберите формат координат РНС.')
    names=model.get('station_names',DEFAULT_MODEL['station_names'])
    if not isinstance(names,dict) or any(not isinstance(names.get(key),str) or not names[key].strip() or len(names[key].strip())>80 for key in ('master','slave1','slave2')):
        raise ValueError('Укажите название каждой станции до 80 символов.')
    model['station_names']={key:names[key].strip() for key in ('master','slave1','slave2')}
    for name in ('master', 'slave1', 'slave2'):
        for key, limit in [('lat', 90), ('lon', 180)]:
            if abs(number(model[name][key])) > limit:
                raise ValueError('Координаты станции вне диапазона.')
    if not 200 < number(model['speed']) < 400:
        raise ValueError('Скорость распространения должна быть в м/мкс, например 299,53.')
    for name in ('base1', 'base2', 'delay1', 'delay2'):
        number(model[name])
    # Lane width resolves the receiver's whole-lane ambiguity. It does not enter the
    # reference line of position, so an empty value simply means "do not resolve".
    for name in ('lane1', 'lane2'):
        if model.get(name) in (None, ''):
            model.pop(name, None)
        elif number(model[name]) <= 0:
            raise ValueError('Ширина дорожки должна быть положительной, в мкс.')
    if model.get('crs'):
        from .coordinates import validate_coordinates
        validate_coordinates(model)
    return model


def from_ranges(master, slave1, slave2, model):
    """Workbook O14/P14: (Di-D0)/gamma + base_i + code_i, microseconds."""
    speed = number(model['speed'])
    return ((slave1-master)/speed+number(model['base1'])+number(model['delay1']),
            (slave2-master)/speed+number(model['base2'])+number(model['delay2']))


class Reference:
    def __init__(self, model):
        self.model = validate_model(model)
        self.geodesic = Geodesic(6378245, 1/298.3) if model['ellipsoid'] == 'krasovsky' else Geodesic.WGS84

    def calculate(self, lat, lon):
        if not -90 <= lat <= 90 or not -180 <= lon <= 180:
            raise ValueError('Координаты ГНСС вне диапазона.')
        distances = []
        for name in ('master', 'slave1', 'slave2'):
            station = self.model[name]
            distances.append(self.geodesic.Inverse(lat, lon, number(station['lat']), number(station['lon']))['s12'])
        return from_ranges(*distances, self.model)

    def solve(self, lp1, lp2, seed_lat, seed_lon):
        """Local inverse of the two RNP equations, on the branch near GNSS."""
        target = number(lp1), number(lp2)
        lat, lon = number(seed_lat), number(seed_lon)
        for _ in range(30):
            actual = self.calculate(lat, lon)
            error = target[0]-actual[0], target[1]-actual[1]
            # Central finite differences, one metre on the selected ellipsoid.
            columns = []
            for azimuth in (0, 90):
                plus = self.geodesic.Direct(lat, lon, azimuth, 1)
                minus = self.geodesic.Direct(lat, lon, azimuth, -1)
                p = self.calculate(plus['lat2'], plus['lon2'])
                m = self.calculate(minus['lat2'], minus['lon2'])
                columns.append(((p[0]-m[0])/2, (p[1]-m[1])/2))
            (a, c), (b, d) = columns
            determinant = a*d-b*c
            norm = math.hypot(a, c)*math.hypot(b, d)
            if norm == 0 or abs(determinant)/norm < 1e-6:
                raise ValueError('Координаты РНС не определены: вырожденная геометрия ЛП.')
            if max(abs(x) for x in error) < 1e-7:
                displacement = self.geodesic.Inverse(seed_lat, seed_lon, lat, lon)
                azimuth = math.radians(displacement['azi1'])
                return {'lat': lat, 'lon': lon, 'distance': displacement['s12'],
                        'north': displacement['s12']*math.cos(azimuth),
                        'east': displacement['s12']*math.sin(azimuth)}
            north = (error[0]*d-b*error[1])/determinant
            east = (a*error[1]-error[0]*c)/determinant
            step = math.hypot(north, east)
            # Damping prevents an isolated corrupted RNP from taking a global branch.
            if step > 5000:
                north *= 5000/step; east *= 5000/step; step = 5000
            next_position = self.geodesic.Direct(lat, lon, math.degrees(math.atan2(east, north)), step)
            lat, lon = next_position['lat2'], next_position['lon2']
            if self.geodesic.Inverse(seed_lat, seed_lon, lat, lon)['s12'] > 100000:
                raise ValueError('Решение РНС дальше 100 км от ГНСС: проверьте ЛП и настройки.')
        raise ValueError('Координаты РНС не сошлись. Проверьте ЛП и настройки станций.')
