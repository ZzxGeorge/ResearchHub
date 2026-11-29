import io
import json
import os
import sqlite3
import subprocess
import sys
import zipfile
from contextlib import closing
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import create_app
from app.backup import restore_backup
from conftest import create


def folder(client,name):
    response=client.post('/api/paper-folders',json={'name':name,'description':'Public reading chain'})
    assert response.status_code==201,response.text
    return response.json()

def assign(client,paper,*folders):
    state=client.get('/api/papers/'+paper['id']+'/folders').json()
    response=client.put('/api/papers/'+paper['id']+'/folders',json={'folder_ids':[f['id'] for f in folders],'expected_version':state['version']})
    assert response.status_code==200,response.text
    return response.json()

def contents(client,folder,**params):
    return client.get('/api/nodes',params={'kind':'paper','folder_id':folder['id'],'sort':'folder',**params}).json()

def current(client,folder,deleted=False):
    return next(f for f in client.get('/api/paper-folders',params={'deleted':deleted}).json()['items'] if f['id']==folder['id'])


def test_one_paper_in_multiple_folders_without_copying_content(client):
    a=folder(client,'World models');b=folder(client,'Beginner chain')
    paper=create(client,'paper','Shared paper',markdown='My original notes',tags=['robotics'],metadata={'year':2024})
    other=create(client,'paper','Unfiled')
    before=client.get('/api/nodes/'+paper['id']).json();history=client.get('/api/nodes/'+paper['id']+'/history').json()
    state=assign(client,paper,a,b)
    assert state['version']==1 and set(state['folder_ids'])=={a['id'],b['id']}
    assert contents(client,a)['items'][0]['id']==contents(client,b)['items'][0]['id']==paper['id']
    assert {f['id'] for f in contents(client,a)['items'][0]['folders']}=={a['id'],b['id']}
    assert contents(client,a,q='original',tag='robotics',year=2024)['total']==1
    assert contents(client,a,q='absent')['total']==0
    assert client.get('/api/nodes?unfiled=true').json()['items'][0]['id']==other['id']
    assert client.get('/api/nodes?kind=paper').json()['total']==2
    assert client.get('/api/nodes/'+paper['id']).json()==before
    assert client.get('/api/nodes/'+paper['id']+'/history').json()==history
    assign(client,paper,b)
    assert contents(client,a)['total']==0 and contents(client,b)['total']==1
    assert client.get('/api/nodes/'+paper['id']).json()==before


def test_memberships_are_atomic_optimistic_and_paper_only(client):
    a=folder(client,'A');b=folder(client,'B');p=create(client)
    assign(client,p,a)
    url='/api/papers/'+p['id']+'/folders'
    assert client.put(url,json={'folder_ids':[b['id']],'expected_version':0}).status_code==409
    assert client.put(url,json={'folder_ids':[b['id'],'missing'],'expected_version':1}).status_code==404
    assert client.put(url,json={'folder_ids':[a['id'],a['id']],'expected_version':1}).status_code==422
    assert client.get(url).json()['folder_ids']==[a['id']]
    assert client.put(url,json={'folder_ids':[a['id']],'expected_version':1}).json()['version']==1
    math=create(client,'mathematics','Keep independent')
    assert client.put('/api/papers/'+math['id']+'/folders',json={'folder_ids':[a['id']],'expected_version':0}).status_code==422
    assert client.get('/api/nodes',params={'kind':'mathematics','folder_id':a['id']}).status_code==422
    assert client.get('/api/nodes',params={'folder_id':a['id'],'unfiled':True}).status_code==422


def test_each_folder_has_independent_order_and_paper_trash_is_reversible(client):
    a=folder(client,'Chain');b=folder(client,'Another chain')
    papers=[create(client,'paper',title) for title in ['Foundations','Extension','Application']]
    for p in papers:assign(client,p,a,b)
    chain=current(client,a)
    request={'paper_id':papers[2]['id'],'direction':'up','expected_version':chain['version']}
    assert client.post('/api/paper-folders/'+a['id']+'/move',json=request).status_code==200
    assert client.post('/api/paper-folders/'+a['id']+'/move',json=request).status_code==409
    assert [p['id'] for p in contents(client,a)['items']]==[papers[0]['id'],papers[2]['id'],papers[1]['id']]
    assert [p['id'] for p in contents(client,b)['items']]==[p['id'] for p in papers]
    assert contents(client,a,limit=1,offset=1)['items'][0]['id']==papers[2]['id']
    stale=current(client,a)['version']
    client.delete('/api/nodes/'+papers[0]['id']+'?expected_version=1')
    assert client.post('/api/paper-folders/'+a['id']+'/move',json={'paper_id':papers[2]['id'],'direction':'down','expected_version':stale}).status_code==409
    assert current(client,a)['count']==2 and contents(client,a)['total']==2
    client.post('/api/nodes/'+papers[0]['id']+'/restore')
    assert contents(client,a)['items'][0]['id']==papers[0]['id'] and current(client,a)['count']==3


def test_rename_soft_delete_restore_and_hidden_memberships(client):
    a=folder(client,'A');b=folder(client,'B');p=create(client)
    assign(client,p,a,b)
    a=current(client,a)
    renamed=client.put('/api/paper-folders/'+a['id'],json={'name':'  Reading chain  ','description':'Start here','expected_version':a['version']}).json()
    assert renamed['name']=='Reading chain' and renamed['count']==1
    assert client.post('/api/paper-folders',json={'name':'reading   CHAIN'}).status_code==409
    assert client.post('/api/paper-folders',json={'name':'   '}).status_code==422
    stale=client.get('/api/papers/'+p['id']+'/folders').json()
    assert client.delete('/api/paper-folders/'+a['id']+'?expected_version='+str(renamed['version'])).status_code==200
    assert client.put('/api/papers/'+p['id']+'/folders',json={'folder_ids':[b['id']],'expected_version':stale['version']}).status_code==409
    assign(client,p)  # Preserve the hidden archived A membership while unfiling active B.
    assert client.get('/api/paper-folders').json()['unfiled_count']==1
    archived=current(client,a,True)
    replacement=folder(client,'Reading chain')
    assert client.post('/api/paper-folders/'+a['id']+'/restore?expected_version='+str(archived['version']),json={}).status_code==409
    client.put('/api/paper-folders/'+replacement['id'],json={'name':'Different','expected_version':replacement['version']})
    assert client.post('/api/paper-folders/'+a['id']+'/restore?expected_version='+str(archived['version']),json={}).status_code==200
    assert contents(client,a)['items'][0]['id']==p['id']
    assert client.get('/api/papers/'+p['id']+'/folders').json()['folder_ids']==[a['id']]


def test_folder_backup_export_and_restore_include_archived_folders_and_order(client,tmp_path):
    a=folder(client,'Keep chain');b=folder(client,'Archived')
    first=create(client,'paper','First');second=create(client,'paper','Second')
    for paper in [first,second]:assign(client,paper,a,b)
    a=current(client,a);client.post('/api/paper-folders/'+a['id']+'/move',json={'paper_id':second['id'],'direction':'up','expected_version':a['version']})
    b=current(client,b);client.delete('/api/paper-folders/'+b['id']+'?expected_version='+str(b['version']))
    before=client.get('/api/export/json').json()
    target=tmp_path/'restored';restore_backup(io.BytesIO(client.post('/api/backup').content),target)
    app=create_app(target)
    with TestClient(app,base_url='http://127.0.0.1') as restored:
        after=restored.get('/api/export/json').json()
        for key in ['paper_folders','paper_folder_memberships','paper_folder_states','nodes','revisions']:
            assert before[key]==after[key]
        assert contents(restored,a)['items'][0]['id']==second['id']
        assert current(restored,b,True)['deleted']
    app.state.workspace.engine.dispose()


def test_manual_paper_merge_carries_folder_links_without_erasing_source_memberships(client):
    a=folder(client,'Original chain');b=folder(client,'Target chain')
    source=create(client,'paper','Source');target=create(client,'paper','Target')
    assign(client,source,a);assign(client,target,b)
    result=client.post('/api/merge',json={'source_id':source['id'],'target_id':target['id'],'source_version':1,'target_version':1})
    assert result.status_code==200,result.text
    assert set(client.get('/api/papers/'+target['id']+'/folders').json()['folder_ids'])=={a['id'],b['id']}
    assert contents(client,a)['items'][0]['id']==target['id']
    client.post('/api/nodes/'+source['id']+'/restore')
    assert contents(client,a)['total']==2


def test_actual_v041_upgrade_backs_up_before_folder_tables_and_preserves_everything(tmp_path):
    root=Path(__file__).resolve().parents[2]
    archive=subprocess.run(['git','archive','--format=zip','v0.4.1','backend'],cwd=root,capture_output=True,check=True)
    old=tmp_path/'old';old.mkdir()
    with zipfile.ZipFile(io.BytesIO(archive.stdout)) as z:z.extractall(old)
    workspace=tmp_path/'upgrade'
    code='''
import sys,json
from app.main import create_app
from fastapi.testclient import TestClient
app=create_app(sys.argv[1])
with TestClient(app,base_url='http://127.0.0.1') as c:
 p=c.post('/api/nodes',json={'kind':'paper','title':'Public preserved paper','markdown':'Original summary'}).json()
 a=c.post('/api/nodes/'+p['id']+'/attachments',files={'file':('public.pdf',b'%PDF-1.4 public')}).json()
 attachment=c.get('/api/nodes/'+p['id']).json()['attachments'][0]
 c.post('/api/reading/annotate',json={'anchor':{'paper_id':p['id'],'attachment_id':a['id'],'pdf_sha256':attachment['sha256'],'page':1,'raw_text':'Public text','cleaned_text':'Public text','rects':[{'page':1,'rect':[1,2,20,12]}]},'annotation':{'markdown':'Original independent annotation'}})
 print(json.dumps(c.get('/api/export/json').json(),ensure_ascii=True))
app.state.workspace.engine.dispose()
'''
    env={**os.environ,'PYTHONPATH':str(old/'backend')};env.pop('RESEARCH_HUB_DESKTOP_TOKEN',None)
    before=json.loads(subprocess.run([sys.executable,'-c',code,str(workspace)],cwd=old,env=env,capture_output=True,text=True,check=True).stdout)
    app=create_app(workspace)
    with TestClient(app,base_url='http://127.0.0.1') as client:
        assert client.get('/api/paper-folders').json()['items']==[]
        assert client.get('/api/paper-folders').json()['unfiled_count']==1
        after=client.get('/api/export/json').json()
        for key in before:
            if key!='exported_at':assert before[key]==after[key],key
    app.state.workspace.engine.dispose()
    backups=list((workspace/'backups').glob('*.zip'));assert len(backups)==1
    target=tmp_path/'pre-upgrade';restore_backup(backups[0],target)
    with closing(sqlite3.connect(target/'database/hub.sqlite3')) as db:
        assert db.execute('SELECT version_num FROM alembic_version').fetchone()[0]=='0004'
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='paper_folders'").fetchone()
    with closing(sqlite3.connect(workspace/'database/hub.sqlite3')) as db:
        assert db.execute('SELECT version_num FROM alembic_version').fetchone()[0]=='0005'
    again=create_app(workspace);again.state.workspace.engine.dispose()
    assert len(list((workspace/'backups').glob('*.zip')))==1
