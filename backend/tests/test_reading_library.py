from sqlalchemy import select
from app.models import AnnotationRevision, Node
from app.backup import restore_backup
from conftest import create
from test_reading import source_data


def annotate(client,source,category='mathematics',markdown='Independent $J$ explanation',**kwargs):
    response=client.post('/api/reading/annotate',json={'anchor':source,'annotation':{'category':category,'markdown':markdown,**kwargs}})
    assert response.status_code==201,response.text
    return response.json()


def test_annotation_library_is_one_authoritative_note_not_paper_summary(client,tmp_path):
    source=source_data(client)
    before=client.get('/api/nodes/'+source['paper_id']).json()
    anchor=annotate(client,source)
    row=client.get('/api/reading/library?kind=mathematics').json()['items'][0]
    assert row['type']=='annotation' and row['source_id']==anchor['id']
    assert row['sources']==[{'id':source['paper_id'],'title':'Two-column paper'}]
    assert row['excerpt']=='Independent $J$ explanation'
    assert client.get('/api/nodes?kind=mathematics&scope=all').json()['total']==0
    response=client.post('/api/reading/annotate',json={'anchor_id':anchor['id'],'annotation':{'category':'algorithm','markdown':'Revised **algorithm**','expected_version':1,'color':'#b6a0ce','label':'Custom label'}})
    assert response.status_code==201,response.text
    assert client.get('/api/reading/library?kind=mathematics').json()['total']==0
    row=client.get('/api/reading/library?kind=algorithm').json()['items'][0]
    assert row['id']==anchor['annotation']['id'] and row['excerpt']=='Revised **algorithm**'
    assert row['label']=='Custom label'  # Color/label do not decide the destination.
    after=client.get('/api/nodes/'+source['paper_id']).json()
    assert (before['markdown'],before['version'])==(after['markdown'],after['version'])
    with client.app.state.workspace.Session() as s:
        revisions=list(s.scalars(select(AnnotationRevision).where(AnnotationRevision.annotation_id==row['id']).order_by(AnnotationRevision.version)))
        assert [client.app.state.workspace.read_note(r.note_path) for r in revisions]==['Independent $J$ explanation','Revised **algorithm**']
    backup=client.post('/api/backup')
    import io
    from fastapi.testclient import TestClient
    from app.main import create_app
    target=tmp_path/'restored'
    restore_backup(io.BytesIO(backup.content),target)
    app=create_app(target)
    with TestClient(app,base_url='http://127.0.0.1') as restored:
        assert restored.get('/api/reading/library?kind=algorithm').json()['items'][0]['excerpt']==row['excerpt']
    app.state.workspace.engine.dispose()


def test_library_categories_english_exclusion_search_and_paging(client):
    source=source_data(client)
    for category in ['important','english','conclusion','custom','mathematics','algorithm','idea','question']:
        annotate(client,source,category,markdown='独立正文 '+category,label='my-tag')
    assert client.get('/api/reading/library').json()['total']==7
    assert client.get('/api/dashboard').json()['library_counts']=={'notes':3,'mathematics':1,'algorithm':1,'idea':1,'question':1}
    notes=client.get('/api/reading/library?kind=notes').json()
    assert notes['total']==3
    assert client.get('/api/reading/library?q=独立正文&tag=my-tag').json()['total']==7
    assert client.get('/api/reading/library?q=english').json()['total']==0
    assert client.get('/api/reading/library?since=2099-01-01').json()['total']==0
    assert client.get('/api/reading/library?until=2000-01-01').json()['total']==0
    assert client.get('/api/reading/library?kind=idea').json()['total']==1
    first=client.get('/api/reading/library?limit=3').json()
    second=client.get('/api/reading/library?limit=3&offset=3').json()
    assert len({n['id'] for n in first['items']+second['items']})==6
    assert first['total']==second['total']==7


def test_library_source_filters_keep_global_and_per_paper_nodes(client):
    first=source_data(client,'First paper');second=source_data(client,'Second paper')
    a=annotate(client,first)
    annotate(client,second)
    global_node=create(client,'mathematics','Reusable definition',markdown='Original global')
    plain=create(client,'mathematics','Unrelated definition')
    local=client.post('/api/papers/'+first['paper_id']+'/knowledge',json={'kind':'mathematics','title':'Local theorem'}).json()
    client.post('/api/sources/'+a['id']+'/links',json={'node_id':global_node['id']})
    data=client.get('/api/reading/library?kind=mathematics&paper_id='+first['paper_id']).json()
    assert {row['id'] for row in data['items']}=={a['annotation']['id'],global_node['id'],local['id']}
    assert client.get('/api/reading/library?kind=mathematics&origin=global').json()['items'][0]['id']==plain['id']
    assert client.get('/api/nodes/'+global_node['id']).json()['markdown']=='Original global'
    paper=client.get('/api/nodes/'+first['paper_id']).json()
    client.delete('/api/nodes/'+paper['id']+'?expected_version='+str(paper['version']))
    assert client.get('/api/reading/library?paper_id='+paper['id']).status_code==404
    rows=client.get('/api/reading/library?kind=mathematics').json()['items']
    assert a['annotation']['id'] not in {row['id'] for row in rows} and local['id'] not in {row['id'] for row in rows}
    assert global_node['id'] in {row['id'] for row in rows}
    client.post('/api/nodes/'+paper['id']+'/restore')
    assert client.get('/api/reading/library?paper_id='+paper['id']).json()['total']==3


def test_library_soft_delete_and_conflict_preserve_saved_markdown(client):
    anchor=annotate(client,source_data(client),'important','My irreplaceable note')
    response=client.post('/api/reading/annotate',json={'anchor_id':anchor['id'],'annotation':{'markdown':'stale','expected_version':0}})
    assert response.status_code==409
    assert client.get('/api/reading/library?kind=notes').json()['items'][0]['excerpt']=='My irreplaceable note'
    client.delete('/api/sources/'+anchor['id']+'/annotation?expected_version=1')
    assert client.get('/api/reading/library').json()['total']==0
    with client.app.state.workspace.Session() as s:
        assert client.app.state.workspace.read_note(s.scalar(select(AnnotationRevision)).note_path)=='My irreplaceable note'
