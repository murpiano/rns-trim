"""Copying one scenario between folders and portable ZIP files."""
from contextlib import closing
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import uuid
import zipfile
import zlib
from .geometry import validate_model
from .navworkspace import validate as validate_navigation

FORMAT = 'calibration-rns-scenario-v1'
MAX_FILE = 2*1024**3
MAX_UNPACKED = 4*1024**3
MAX_MEMBERS = 5000
BROKEN = 'Файл сценария повреждён или имеет неверный формат.'


class ScenarioFileError(ValueError):
    """A message that can be shown to the user as is."""


# Only these tables belong to a scenario. Everything else in a project file is ignored.
TABLES = {
    'points': ('id TEXT PRIMARY KEY, body TEXT NOT NULL', ('id', 'body')),
    'settings': ('id INTEGER PRIMARY KEY, body TEXT NOT NULL', ('id', 'body')),
    'rns_systems': ('id TEXT PRIMARY KEY, body TEXT NOT NULL', ('id', 'body')),
    'waypoints': ('id TEXT PRIMARY KEY, body TEXT NOT NULL', ('id', 'body')),
    'track': ('id INTEGER PRIMARY KEY, session TEXT, body TEXT NOT NULL', ('id', 'session', 'body')),
    'recordings': ('id TEXT PRIMARY KEY, body TEXT NOT NULL', ('id', 'body')),
    'readings': ('id INTEGER PRIMARY KEY, recording TEXT NOT NULL, body TEXT NOT NULL', ('id', 'recording', 'body')),
    'track_raw': ('reading INTEGER PRIMARY KEY, recording TEXT NOT NULL, body TEXT NOT NULL', ('reading', 'recording', 'body')),
    'track_messages': ('id INTEGER PRIMARY KEY, recording TEXT NOT NULL, body TEXT NOT NULL', ('id', 'recording', 'body')),
    'phases': ('id INTEGER PRIMARY KEY, body TEXT NOT NULL', ('id', 'body')),
    'grid_cells': ('cell TEXT, phase INTEGER, body TEXT NOT NULL, PRIMARY KEY(cell,phase)', ('cell', 'phase', 'body')),
    'grid_tables': ('id TEXT PRIMARY KEY, body TEXT NOT NULL', ('id', 'body')),
    'work_options': ('key TEXT PRIMARY KEY, body TEXT NOT NULL', ('key', 'body')),
    'processing': ('key TEXT PRIMARY KEY, body TEXT NOT NULL', ('key', 'body')),
}
CAPTURE_NAME = re.compile(r'[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}\.jsonl')
CSV_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,150}\.csv')


CLIENT_SETTINGS = 'client-settings.json'
MAX_CLIENT_SETTINGS = 10*1024**2


def _reject(value):
    raise ValueError(BROKEN)


def _parse(body):
    if not isinstance(body, str):
        raise ValueError(BROKEN)
    value = json.loads(body, parse_constant=_reject)
    if not isinstance(value, dict):
        raise ValueError(BROKEN)
    return value


def _dumps(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def copy(source, target, portable=False, trusted=True):
    """Copy measurements, routes and recordings of one scenario into an empty folder.

    portable: drop folders that exist only on this computer.
    trusted: False for a file from outside; rows are checked and stored paths are ignored.
    """
    source, target = Path(source), Path(target)
    (target/'recordings').mkdir(parents=True, exist_ok=True)
    database = source/'project.sqlite3'
    if not database.exists():
        if not trusted:
            raise ValueError(BROKEN)
        # A scenario that was never opened has no file yet: copy it as an empty one.
        with closing(sqlite3.connect(str(target/'project.sqlite3'))) as new:
            for name, (schema, _) in TABLES.items():
                new.execute(f'CREATE TABLE {name}({schema})')
            new.commit()
    else:
        with closing(sqlite3.connect(str(database), timeout=10)) as old, closing(sqlite3.connect(str(target/'project.sqlite3'))) as new:
            old.execute('PRAGMA trusted_schema=OFF')
            old.execute('PRAGMA query_only=ON')
            if not trusted and old.execute('PRAGMA quick_check(1)').fetchone()[0] != 'ok':
                raise ValueError(BROKEN)
            old.execute('BEGIN')
            present = {row[0] for row in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for name, (schema, columns) in TABLES.items():
                new.execute(f'CREATE TABLE {name}({schema})')
                if name not in present:
                    continue
                for row in old.execute(f'SELECT {",".join(columns)} FROM {name} ORDER BY rowid'):
                    values = _row(name, dict(zip(columns, row)), source, target, portable, trusted)
                    if values is not None:
                        new.execute(f'INSERT INTO {name} VALUES ({",".join("?"*len(columns))})', [values[c] for c in columns])
            old.rollback()
            new.commit()
    captures = source/'captures'
    if captures.is_dir():
        for item in captures.iterdir():
            if item.is_file() and CAPTURE_NAME.fullmatch(item.name):
                (target/'captures').mkdir(exist_ok=True)
                shutil.copyfile(item, target/'captures'/item.name)
    navigation = source/'navigation.json'
    if navigation.exists():
        document = json.loads(navigation.read_text(encoding='utf-8'))
        if not trusted:
            if not isinstance(document, dict):
                raise ValueError(BROKEN)
            document = validate_navigation(document) | {'revision': 1}
        (target/'navigation.json').write_text(_dumps(document), encoding='utf-8')
    settings = source/CLIENT_SETTINGS
    if settings.exists():
        if settings.stat().st_size>MAX_CLIENT_SETTINGS:
            raise ValueError(BROKEN)
        value = _parse(settings.read_text(encoding='utf-8'))
        if len(value)>200 or not all(isinstance(k, str) and isinstance(v, str) and len(k) <= 100 for k, v in value.items()):
            raise ValueError(BROKEN)
        (target/CLIENT_SETTINGS).write_text(_dumps(value), encoding='utf-8')


def _row(name, row, source, target, portable, trusted):
    if not trusted:
        body = json.loads(row['body'], parse_constant=_reject) if name == 'work_options' else _parse(row['body'])
        if name == 'phases':
            body['id'] = row['id']
        if name == 'settings' and row['id'] == 1:
            validate_model(body)
        if name == 'settings' and row['id'] == 3 and (set(body) != {'id'} or body['id'] is not None and (not isinstance(body['id'], str) or len(body['id']) > 100)):
            raise ValueError(BROKEN)
        row['body'] = _dumps(body)
    if name == 'work_options' and row['key'] == 'logs' and portable:
        return None
    if name == 'recordings':
        body = json.loads(row['body'])
        path = body.pop('path', None)
        if not trusted:
            path = None
        filename = str(body.get('filename', ''))
        original = Path(path) if path else source/'recordings'/filename
        if not CSV_NAME.fullmatch(filename) or (target/'recordings'/filename).exists():
            if not trusted:
                raise ValueError(BROKEN)
            filename = uuid.uuid4().hex+'.csv'
        body['filename'] = filename
        if original.is_file():
            shutil.copyfile(original, target/'recordings'/filename)
        elif trusted:
            raise ValueError(f'Файл записи «{filename}» отсутствует. Экспорт сценария прерван.')
        else:
            raise ValueError(BROKEN)
        row['body'] = _dumps(body)
    return row


def export(work, source):
    """Return one scenario as ZIP bytes."""
    with TemporaryDirectory() as folder:
        root = Path(folder)
        copy(source, root, portable=True)
        manifest = {'format': FORMAT} | {k: work[k] for k in ('name', 'description', 'area', 'lat', 'lon', 'radius', 'lat_step', 'lon_step', 'crs', 'created', 'centre_history') if k in work}
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('scenario.json', _dumps(manifest))
            for path in sorted(root.rglob('*')):
                if path.is_file():
                    archive.write(path, path.relative_to(root).as_posix())
        return output.getvalue()


def unpack(file, target):
    """Check a ZIP from outside, copy it into an empty folder and return its manifest."""
    try:
        with zipfile.ZipFile(file) as archive, TemporaryDirectory() as folder:
            root = Path(folder)
            members = archive.infolist()
            if len(members) > MAX_MEMBERS or sum(m.file_size for m in members) > MAX_UNPACKED:
                raise ScenarioFileError('Файл сценария слишком большой.')
            names = [m.filename for m in members]
            if len(set(names)) != len(names) or 'scenario.json' not in names:
                raise ValueError(BROKEN)
            for member in members:
                if member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise ValueError(BROKEN)
                path = PurePosixPath(member.filename)
                recording = len(path.parts) == 2 and path.parts[0] == 'recordings' and CSV_NAME.fullmatch(path.parts[1])
                capture = len(path.parts) == 2 and path.parts[0] == 'captures' and CAPTURE_NAME.fullmatch(path.parts[1])
                if member.filename not in ('scenario.json', 'project.sqlite3', 'navigation.json', CLIENT_SETTINGS) and not recording and not capture:
                    raise ValueError(BROKEN)
                destination = root.joinpath(*path.parts)
                destination.parent.mkdir(exist_ok=True)
                with archive.open(member) as source, destination.open('xb') as out:
                    shutil.copyfileobj(source, out)
            manifest = _parse((root/'scenario.json').read_text(encoding='utf-8'))
            if manifest.get('format') != FORMAT:
                raise ValueError(BROKEN)
            copy(root, target, portable=True, trusted=False)
            return manifest
    except ScenarioFileError:
        raise
    except (ValueError, UnicodeError, zipfile.BadZipFile, zlib.error, sqlite3.Error, KeyError, TypeError, AttributeError, RecursionError, RuntimeError, EOFError) as error:
        raise ScenarioFileError(BROKEN) from error
