"""HTTP integration: work isolation, CSV export, same-origin mutations."""
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import urllib.error
import urllib.request
from calibration.server import handler_for
from helper import opened

with TemporaryDirectory() as tmp:
    app=opened(Path(tmp));server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(app))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    def request(path,data=None,work=None,origin=None):
        headers={'Origin':origin or base,'Content-Type':'application/json'}
        if work:headers['X-Work-Id']=work
        req=urllib.request.Request(base+path,json.dumps(data).encode() if data is not None else None,headers=headers)
        try:
            with urllib.request.urlopen(req,timeout=10) as response:return response.status,response.read()
        except urllib.error.HTTPError as error:return error.code,error.read()
    try:
        old=app.work['id']
        status,body=request('/api/works/create',{'name':'HTTP','lat':59.029,'lon':26.05448},work=old)
        assert status==200,body
        key=json.loads(body)['id']
        assert request('/api/works/open',{'id':key},work=old)[0]==200
        assert request('/api/analysis',{},work=old)[0]==409
        assert request('/api/analysis',{},work=key)[0]==200
        assert request('/api/works/create',{'name':'bad','lat':60,'lon':27},origin='https://example.invalid')[0]==403
        app.capture.state['running']=True
        status,body=request('/api/logger/start',{'name':'HTTP','interval':1},work=key);assert status==200,body
        record=json.loads(body)
        app.workflow.write({'utc':'2026-11-10T12:00:00Z','source_time':'12:00:00','gnss_lat':59.029,'gnss_lon':26.05448},clock=0)
        assert request('/api/logger/pause',{},work=key)[0]==200
        assert request('/api/logger/resume',{},work=key)[0]==200
        app.workflow.write({'utc':'2026-11-10T12:00:02Z','source_time':'12:00:02','gnss_lat':59.029,'gnss_lon':26.05448},clock=2)
        assert request('/api/logger/stop',{},work=key)[0]==200
        status,body=request('/api/recording/download?id='+record['id']);assert status==200
        assert b'\n\n\n' in body and b'gnss_lat' in body
        assert json.loads(request('/api/readings',work=key)[1])['total']==2
        assert request('/api/logger/start')[0]==400
        print('PASS: HTTP work guard, same-origin validation, logger lifecycle, CSV export and reading pagination.')
    finally:app.capture.stop();server.shutdown();server.server_close();thread.join()
