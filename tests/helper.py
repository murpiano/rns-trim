"""Open a scenario for tests: the application starts without one."""
from calibration.server import Application


def opened(root, name='Проверка'):
    app = Application(root)
    works = app.works.list()
    app.open_work(works[0]['id'] if works else app.works.create({'name': name})['id'])
    if not app.active_rns_id():app.api('/api/rns-systems/save', {'model':app.model()})
    return app
