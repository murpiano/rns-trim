"""Native Windows backend entry; code and writable measurements may live separately."""
from pathlib import Path
import shutil
import sys
from http.server import ThreadingHTTPServer
root=Path(sys.argv[1]);data_root=Path(sys.argv[2]);sys.path.insert(0,str(root))
from calibration.server import Application,handler_for


def migrate_data_once():
    """Keep desktop measurements local; import the previous workspace once."""
    source=root/'data'
    destination=data_root/'data'
    if source.resolve()==destination.resolve() or not (source/'works.sqlite3').exists() or (destination/'works.sqlite3').exists():
        return
    destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.copytree(source,destination,dirs_exist_ok=True)


migrate_data_once()
application=Application(data_root,Path(sys.argv[4]) if len(sys.argv)>4 else None)
application.root=root
server=ThreadingHTTPServer(('127.0.0.1',int(sys.argv[3]) if len(sys.argv)>3 else 8765),handler_for(application))
print('RNS desktop backend ready',flush=True)
try:server.serve_forever()
finally:
    application.close();server.server_close()
