import io
import json
import os
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import create_app
from app.backup import restore_backup

ROOT=Path(__file__).resolve().parents[2]

def test_v030_words_removed_once_with_automatic_backup_and_annotations_preserved(tmp_path):
    archive=subprocess.run(['git','archive','--format=zip','v0.3.0','backend'],cwd=ROOT,capture_output=True,check=True)
    old=tmp_path/'old';old.mkdir()
    with zipfile.ZipFile(io.BytesIO(archive.stdout)) as z:z.extractall(old)
    workspace=tmp_path/'upgrade'
    code='''
import json,sys
from fastapi.testclient import TestClient
from app.main import create_app
app=create_app(sys.argv[1])
with TestClient(app,base_url='http://127.0.0.1') as c:
 p=c.post('/api/nodes',json={'kind':'paper','title':'Preserve paper','markdown':'Handwritten notes'}).json()
 v=c.post('/api/nodes',json={'kind':'vocabulary','title':'posterior','metadata':{'meaning':'Original meaning'}}).json()
 c.post('/api/reviews/'+v['id'],json={'rating':'good','expected_version':1})
 a=c.post('/api/nodes/'+p['id']+'/attachments',files={'file':('public.pdf',b'%PDF-1.4 test')}).json()
 attachment=c.get('/api/nodes/'+p['id']).json()['attachments'][0]
 data={'paper_id':p['id'],'attachment_id':a['id'],'pdf_sha256':attachment['sha256'],'page':1,'raw_text':'posterior','cleaned_text':'posterior','rects':[{'page':1,'rect':[1,2,20,12]}]}
 orphan=c.post('/api/sources',json=data).json()
 c.post('/api/sources/'+orphan['id']+'/links',json={'node_id':v['id']})
 keep=c.post('/api/sources',json=data).json()
 c.put('/api/sources/'+keep['id']+'/annotation',json={'color':'#e6cb73','label':'重要内容','markdown':'Keep this $x^2$ explanation'})
 print(json.dumps({'export':c.get('/api/export/json').json(),'paper':p['id'],'word':v['id'],'orphan':orphan['id'],'keep':keep['id']},ensure_ascii=True))
app.state.workspace.engine.dispose()
'''
    env={**os.environ,'PYTHONPATH':str(old/'backend')};env.pop('RESEARCH_HUB_DESKTOP_TOKEN',None)
    result=subprocess.run([sys.executable,'-c',code,str(workspace)],cwd=old,env=env,capture_output=True,text=True,check=True)
    before=json.loads(result.stdout)
    app=create_app(workspace)
    with TestClient(app,base_url='http://127.0.0.1') as c:
        assert c.get('/api/nodes?kind=vocabulary').json()['total']==0
        assert all(n['kind']!='vocabulary' for n in c.get('/api/nodes?deleted=true').json()['items'])
        assert c.get('/api/sources/'+before['orphan']).status_code==404
        source=c.get('/api/sources/'+before['keep']).json()
        assert source['annotation']['category']=='important' and source['annotation']['markdown']=='Keep this $x^2$ explanation'
        assert c.get('/api/nodes/'+before['paper']).json()['markdown']=='Handwritten notes'
        after=c.get('/api/export/json').json()
        assert after['review_history']==before['export']['review_history']
        assert after['review_states']==before['export']['review_states']
        assert after['annotation_revisions'][0]['note_path']==before['export']['annotation_revisions'][0]['note_path']
        word=next(n for n in after['nodes'] if n['id']==before['word']);assert word['deleted'] and word['version']==2
    app.state.workspace.engine.dispose()
    again=create_app(workspace);again.state.workspace.engine.dispose()
    backups=list((workspace/'backups').glob('*.zip'));assert len(backups)==1
    target=tmp_path/'pre-upgrade';restore_backup(backups[0],target)
    with sqlite3.connect(target/'database/hub.sqlite3') as db:
        assert db.execute('SELECT version_num FROM alembic_version').fetchone()[0]=='0003'
        assert db.execute('SELECT deleted FROM nodes WHERE id=?',(before['word'],)).fetchone()[0]==0
