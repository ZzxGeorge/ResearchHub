"""Local reading provenance. Coordinates are PDF user-space points, never screen pixels."""
import hashlib
import json
from datetime import date
from typing import Literal
from fastapi import APIRouter, HTTPException, Query
from pydantic import Field, model_validator
from sqlalchemy import select, or_
from .models import SourceAnchor, SourceLink, Annotation, AnnotationRevision, PaperReadingState, Attachment, Node, Relation, ReviewState
from .schemas import Strict, NodeInput, Entry, normalize
from .services import get_node, node_dict, save_node, check_version, merge_data, candidates, add_relation, state_dict
from .workspace import uid, now, dumps


class PageRect(Strict):
    page: int = Field(ge=1, le=100000)
    rect: tuple[float, float, float, float]

    @model_validator(mode='after')
    def valid(self):
        import math
        x0, y0, x1, y1 = self.rect
        if not all(math.isfinite(v) and abs(v) <= 1000000 for v in self.rect) or x1 <= x0 or y1 <= y0:
            raise ValueError('选区必须是有限、非空的 PDF 坐标矩形')
        return self


class AnchorInput(Strict):
    paper_id: str
    attachment_id: str
    pdf_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    page: int = Field(ge=1, le=100000)
    printed_page: str = Field(default='', max_length=200)
    raw_text: str = Field(min_length=1, max_length=200000)
    cleaned_text: str = Field(min_length=1, max_length=200000)
    context: str = Field(default='', max_length=200000)
    section: str = Field(default='', max_length=2000)
    rects: list[PageRect] = Field(min_length=1, max_length=2048)
    notes: str = Field(default='', max_length=100000)

    @model_validator(mode='after')
    def valid(self):
        if self.page != min(r.page for r in self.rects):
            raise ValueError('来源页码必须等于选区的起始文件页码（从 1 开始）')
        if not self.raw_text.strip() or not self.cleaned_text.strip():
            raise ValueError('原文不能为空')
        return self


class AnnotationInput(Strict):
    color: str = Field(default='#e6cb73', pattern=r'^#[a-fA-F0-9]{6}$')
    label: str = Field(default='重要内容', max_length=200)
    markdown: str = Field(default='', max_length=500000)
    expected_version: int = Field(default=0, ge=0)
    category: Literal['important','english','mathematics','algorithm','conclusion','question','idea','custom'] = 'important'
    provenance: Literal['paper','personal','ai','external'] = 'personal'

class AnnotateInput(Strict):
    anchor: AnchorInput | None = None
    anchor_id: str | None = None
    annotation: AnnotationInput
    add_to_note: bool = False  # Legacy client field, ignored since v0.4.1.

    @model_validator(mode='after')
    def valid(self):
        if (self.anchor is None)==(self.anchor_id is None):raise ValueError('必须且只能指定一个原文来源')
        return self

class GlobalKnowledgeInput(Strict):
    expected_version: int = Field(ge=1)
    target_id: str | None = None
    target_version: int | None = Field(default=None,ge=1)


class CaptureInput(Strict):
    anchor: AnchorInput | None = None
    anchor_id: str | None = None
    node: NodeInput
    mode: Literal['new', 'append', 'edit'] = 'new'
    target_id: str | None = None
    expected_version: int | None = Field(default=None, ge=1)
    provenance: Literal['paper', 'personal', 'ai', 'external'] = 'personal'
    annotation: AnnotationInput | None = None

    @model_validator(mode='after')
    def valid(self):
        if (self.anchor is None) == (self.anchor_id is None):
            raise ValueError('必须且只能指定一个原文来源')
        if self.node.kind == 'paper':
            raise ValueError('论文笔记通过原文插入功能保存')
        if self.mode != 'new' and (not self.target_id or self.expected_version is None):
            raise ValueError('关联或编辑已有条目必须提供目标和版本')
        return self


class LinkInput(Strict):
    node_id: str


class ReadingWorkspaceInput(Strict):
    mode: Literal['note', 'pdf', 'split'] = 'note'
    split_width: int = Field(default=55, ge=25, le=75)
    panel_tab: Literal['notes', 'annotations', 'vocabulary', 'mathematics', 'algorithm', 'idea', 'question'] = 'annotations'
    selected_anchor: str = Field(default='', max_length=100)
    selected_node: str = Field(default='', max_length=100)
    attachment_id: str = Field(default='', max_length=100)
    draft: dict | None = None

    @model_validator(mode='after')
    def valid(self):
        if len(dumps(self.draft).encode()) > 2500000:
            raise ValueError('快速录入草稿超过 2.5 MB，请下载后整理')
        return self


def eligible_vocabulary(n):
    """A collected word has no flashcard answer until a meaning is supplied."""
    m = json.loads(n.metadata_json)
    return n.kind == 'vocabulary' and bool((m.get('meaning') or '').strip() or (m.get('contextual_meaning') or '').strip())


def attachment_for(s, paper_id, attachment_id):
    paper = get_node(s, paper_id)
    a = s.get(Attachment, attachment_id)
    if paper.kind != 'paper' or not a or a.node_id != paper.id or a.media_type != 'application/pdf':
        raise HTTPException(422, '来源必须是当前论文的 PDF 附件')
    return a


def verify_file(ws, attachment, expected):
    if attachment.sha256 != expected:
        raise HTTPException(409, 'PDF 文件版本已变化。旧来源已保留，请在正确文件中重新定位。')
    path = ws.path(attachment.path)
    if not path.is_file():
        raise HTTPException(409, '来源 PDF 文件缺失。请恢复原附件后再定位。')
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise HTTPException(409, 'PDF 内容与保存的版本不符，已阻止应用旧坐标。请恢复原文件或重新定位。')


def get_anchor(s, anchor_id):
    a = s.get(SourceAnchor, anchor_id)
    if not a or a.deleted:
        raise HTTPException(404, '原文定位不存在或已删除')
    get_node(s, a.paper_id)
    return a


def create_anchor(s, ws, data):
    attachment = attachment_for(s, data.paper_id, data.attachment_id)
    verify_file(ws, attachment, data.pdf_sha256)
    values = data.model_dump(exclude={'rects'})
    anchor = SourceAnchor(id=uid(), **values, rects_json=dumps([r.model_dump() for r in data.rects]),
                          version=1, deleted=False, created_at=now(), updated_at=now())
    s.add(anchor)
    s.flush()
    return anchor


def annotation_dict(ws, a):
    return {**{k: getattr(a, k) for k in ['id', 'anchor_id', 'color', 'label','category','provenance', 'version', 'deleted', 'created_at', 'updated_at']}, 'markdown': ws.read_note(a.note_path)}


def anchor_dict(s, ws, a, include_nodes=True):
    result = {k: getattr(a, k) for k in ['id', 'paper_id', 'attachment_id', 'pdf_sha256', 'page', 'printed_page', 'raw_text',
                                       'cleaned_text', 'context', 'section', 'notes', 'version', 'deleted', 'created_at', 'updated_at']}
    result['rects'] = json.loads(a.rects_json)
    paper = s.get(Node, a.paper_id)
    attachment = s.get(Attachment, a.attachment_id)
    result['paper_title'] = paper.title if paper else '来源论文缺失'
    result['available'] = bool(paper and not paper.deleted and attachment and attachment.sha256 == a.pdf_sha256 and ws.path(attachment.path).is_file())
    annotation = s.scalar(select(Annotation).where(Annotation.anchor_id == a.id))
    result['annotation'] = annotation_dict(ws, annotation) if annotation and not annotation.deleted else None
    result['annotation_revision'] = annotation.version if annotation else 0
    if include_nodes:
        result['nodes'] = [node_dict(n) for n in s.scalars(select(Node).join(SourceLink, SourceLink.node_id == Node.id)
                          .where(SourceLink.anchor_id == a.id, Node.deleted == False))]
    return result


def link_source(s, a, node_id):
    n=get_node(s, node_id)
    if n.scope_paper_id and n.scope_paper_id!=a.paper_id:raise HTTPException(422,'不能跨论文关联本篇专属知识')
    if not s.get(SourceLink, (a.id, node_id)):
        s.add(SourceLink(anchor_id=a.id, node_id=node_id, created_at=now()))
    s.flush()


def save_annotation(s, ws, a, data):
    old = s.scalar(select(Annotation).where(Annotation.anchor_id == a.id))
    if old:
        check_version(old, data.expected_version)
    else:
        if data.expected_version != 0:
            raise HTTPException(409, '批注版本已变化，请刷新')
        old = Annotation(id=uid(), anchor_id=a.id, version=0, created_at=now())
        s.add(old)
    old.color, old.label = data.color, data.label
    old.category, old.provenance = data.category, data.provenance
    old.deleted, old.updated_at, old.version = False, now(), old.version + 1
    old.note_path = ws.write_note('annotation', old.id, old.version, data.markdown)
    s.flush()
    s.add(AnnotationRevision(id=uid(), annotation_id=old.id, version=old.version, note_path=old.note_path,
                            snapshot=dumps({'color':old.color,'label':old.label,'category':old.category,'provenance':old.provenance}), created_at=now()))
    s.flush()
    return old


def reading_export(s, ws):
    def rows(model):
        return [{col.name: getattr(r, col.name) for col in model.__table__.columns} for r in s.scalars(select(model))]
    return {'source_anchors': rows(SourceAnchor), 'source_links': rows(SourceLink), 'annotations': [dict(row, markdown=ws.read_note(row['note_path'])) for row in rows(Annotation)],
            'annotation_revisions': [dict(row, markdown=ws.read_note(row['note_path'])) for row in rows(AnnotationRevision)],
            'paper_reading_states': rows(PaperReadingState), 'reading_data_version': '1.0'}


def reading_router(ws):
    r = APIRouter(prefix='/api')

    @r.get('/reading/library')
    def reading_library(kind:Literal['all','notes','mathematics','algorithm','idea','question']='all',
                        q:str='',paper_id:str|None=None,origin:Literal['all','global','paper']='all',
                        tag:str='',status:str='',sort:Literal['updated','title']='updated',since:date|None=None,until:date|None=None,
                        limit:int=Query(100,ge=1,le=500),offset:int=Query(0,ge=0)):
        """A projection of authoritative annotations and Nodes, never a second note copy."""
        with ws.lock,ws.Session() as s:
            papers={n.id:n for n in s.scalars(select(Node).where(Node.kind=='paper',Node.deleted==False))}
            if paper_id and paper_id not in papers:raise HTTPException(404,'来源论文不存在或已在回收站')
            anchors=list(s.scalars(select(SourceAnchor).where(SourceAnchor.deleted==False,SourceAnchor.paper_id.in_(papers))))
            by_anchor={a.id:a for a in anchors}
            node_papers={}
            for link in s.scalars(select(SourceLink).where(SourceLink.anchor_id.in_(by_anchor))):
                node_papers.setdefault(link.node_id,set()).add(by_anchor[link.anchor_id].paper_id)
            items=[]
            def sources(ids):return [{'id':pid,'title':papers[pid].title} for pid in sorted(ids) if pid in papers]
            def matches(text,tags,pids,is_paper,item_status,updated):
                return (not q or normalize(q) in normalize(text)) and (not tag or tag in tags) and (not status or status==item_status) and (not paper_id or paper_id in pids) and (origin=='all' or (origin=='paper')==is_paper) and (not since or updated>=str(since)) and (not until or updated<=str(until)+'T23:59:59.999999+00:00')
            if kind!='notes':
                for n in s.scalars(select(Node).where(Node.deleted==False,Node.kind.in_(['mathematics','algorithm','idea','question']))):
                    if kind!='all' and n.kind!=kind:continue
                    if n.scope_paper_id and n.scope_paper_id not in papers:continue
                    pids=set(node_papers.get(n.id,[]))
                    if n.scope_paper_id:pids.add(n.scope_paper_id)
                    data=node_dict(n);text=ws.read_note(n.note_path)
                    if not matches(n.title+' '+text+' '+n.tags_json+' '+n.metadata_json,data['tags'],pids,bool(pids),n.status,n.updated_at):continue
                    items.append({**data,'type':'node','sources':sources(pids),'excerpt':text[:240]})
            for annotation in s.scalars(select(Annotation).where(Annotation.deleted==False,Annotation.category!='english')):
                a=by_anchor.get(annotation.anchor_id)
                if not a:continue
                category_kind=annotation.category if annotation.category in ['mathematics','algorithm','idea','question'] else 'notes'
                if kind not in ['all',category_kind]:continue
                text=ws.read_note(annotation.note_path);title=a.cleaned_text[:100];tags=[annotation.label] if annotation.label else []
                if not matches(title+' '+a.context+' '+text+' '+annotation.label,tags,{a.paper_id},True,'annotation',annotation.updated_at):continue
                items.append({'id':annotation.id,'type':'annotation','kind':category_kind,'source_id':a.id,'title':title,
                              'category':annotation.category,'color':annotation.color,'label':annotation.label,'status':'annotation',
                              'tags':tags,'sources':sources({a.paper_id}),'page':a.page,'version':annotation.version,
                              'created_at':annotation.created_at,'updated_at':annotation.updated_at,'excerpt':text[:240]})
            items.sort(key=(lambda item:normalize(item['title'])) if sort=='title' else (lambda item:item['updated_at']),reverse=sort!='title')
            return {'items':items[offset:offset+limit],'total':len(items),'papers':sources(papers)}

    @r.get('/attachments/{attachment_id}/integrity')
    def attachment_integrity(attachment_id: str, sha256: str):
        with ws.lock, ws.Session() as s:
            a = s.get(Attachment, attachment_id)
            if not a:
                raise HTTPException(404, 'PDF 不存在')
            get_node(s, a.node_id)
            verify_file(ws, a, sha256)
            return {'verified': True, 'sha256': a.sha256}

    @r.post('/sources', status_code=201)
    def source_create(data: AnchorInput):
        with ws.lock, ws.Session.begin() as s:
            return anchor_dict(s, ws, create_anchor(s, ws, data))

    @r.post('/reading/annotate', status_code=201)
    def annotate(data:AnnotateInput):
        with ws.lock,ws.Session.begin() as s:
            a=get_anchor(s,data.anchor_id) if data.anchor_id else create_anchor(s,ws,data.anchor)
            if data.anchor_id:verify_file(ws,attachment_for(s,a.paper_id,a.attachment_id),a.pdf_sha256)
            save_annotation(s,ws,a,data.annotation)
            return anchor_dict(s,ws,a)

    @r.post('/papers/{paper_id}/knowledge',status_code=201)
    def create_paper_knowledge(paper_id:str,data:NodeInput,global_node_id:str|None=None):
        with ws.lock,ws.Session.begin() as s:
            if get_node(s,paper_id).kind!='paper' or data.kind not in ['mathematics','algorithm']:
                raise HTTPException(422,'本篇知识库支持数学和算法')
            global_node=get_node(s,global_node_id) if global_node_id else None
            if global_node and (global_node.scope_paper_id or global_node.kind!=data.kind):raise HTTPException(422,'需选择同类型的全局知识')
            n=save_node(s,ws,data,scope_paper_id=paper_id)
            add_relation(s,n.id,paper_id,'derived_from','本篇独立知识笔记')
            if global_node:
                add_relation(s,n.id,global_node.id,'related_to','从全局复制为本篇独立笔记')
                for anchor in s.scalars(select(SourceAnchor).join(SourceLink,SourceLink.anchor_id==SourceAnchor.id).where(SourceLink.node_id==global_node.id,SourceAnchor.paper_id==paper_id,SourceAnchor.deleted==False)):
                    link_source(s,anchor,n.id)
            return node_dict(n,ws)

    @r.post('/nodes/{node_id}/publish-global',status_code=201)
    def publish_global(node_id:str,data:GlobalKnowledgeInput):
        with ws.lock,ws.Session.begin() as s:
            n=get_node(s,node_id);check_version(n,data.expected_version)
            if not n.scope_paper_id or n.kind not in ['mathematics','algorithm']:
                raise HTTPException(422,'请选择本篇数学或算法知识')
            get_node(s,n.scope_paper_id)
            target=get_node(s,data.target_id) if data.target_id else None
            if target:
                if target.scope_paper_id or target.kind!=n.kind:raise HTTPException(422,'需选择同类型的全局知识')
                check_version(target,data.target_version)
            value=NodeInput(**{k:v for k,v in node_dict(n,ws).items() if k in NodeInput.model_fields})
            if target:value=merge_data(ws,target,value)
            global_node=save_node(s,ws,value,target)
            for link in s.scalars(select(SourceLink).where(SourceLink.node_id==n.id)):
                anchor=s.get(SourceAnchor,link.anchor_id)
                if anchor and not anchor.deleted:link_source(s,anchor,global_node.id)
            add_relation(s,n.id,global_node.id,'related_to','本篇知识整理至全局，独立保留两份笔记')
            add_relation(s,global_node.id,n.scope_paper_id,'derived_from','整理自本篇知识')
            return node_dict(global_node,ws)

    @r.get('/sources/{anchor_id}')
    def source_resolve(anchor_id: str):
        with ws.lock, ws.Session() as s:
            a = get_anchor(s, anchor_id)
            attachment = attachment_for(s, a.paper_id, a.attachment_id)
            verify_file(ws, attachment, a.pdf_sha256)
            return anchor_dict(s, ws, a)

    @r.delete('/sources/{anchor_id}')
    def source_delete(anchor_id: str, expected_version: int = Query(ge=1)):
        with ws.lock, ws.Session.begin() as s:
            a = get_anchor(s, anchor_id)
            check_version(a, expected_version)
            a.deleted, a.version, a.updated_at = True, a.version + 1, now()
            return {'deleted': True, 'knowledge_preserved': True}

    @r.post('/sources/{anchor_id}/links')
    def source_link(anchor_id: str, data: LinkInput):
        with ws.lock, ws.Session.begin() as s:
            a = get_anchor(s, anchor_id)
            link_source(s, a, data.node_id)
            return anchor_dict(s, ws, a)

    @r.delete('/sources/{anchor_id}/links/{node_id}')
    def source_unlink(anchor_id: str, node_id: str):
        with ws.lock, ws.Session.begin() as s:
            get_anchor(s, anchor_id)
            link = s.get(SourceLink, (anchor_id, node_id))
            if link:
                s.delete(link)
            return {'unlinked': True, 'knowledge_preserved': True}

    @r.put('/sources/{anchor_id}/annotation')
    def annotation_save(anchor_id: str, data: AnnotationInput):
        with ws.lock, ws.Session.begin() as s:
            a = get_anchor(s, anchor_id)
            return annotation_dict(ws, save_annotation(s, ws, a, data))

    @r.delete('/sources/{anchor_id}/annotation')
    def annotation_delete(anchor_id: str, expected_version: int = Query(ge=1)):
        with ws.lock, ws.Session.begin() as s:
            get_anchor(s, anchor_id)
            old = s.scalar(select(Annotation).where(Annotation.anchor_id == anchor_id, Annotation.deleted == False))
            if not old:
                raise HTTPException(404, '批注不存在')
            check_version(old, expected_version)
            old.deleted, old.version, old.updated_at = True, old.version + 1, now()
            return {'deleted': True, 'sources_preserved': True, 'knowledge_preserved': True}

    @r.get('/nodes/{node_id}/sources')
    def node_sources(node_id: str):
        with ws.lock, ws.Session() as s:
            get_node(s, node_id)
            return [anchor_dict(s, ws, a) for a in s.scalars(select(SourceAnchor)
                    .join(SourceLink, SourceLink.anchor_id == SourceAnchor.id)
                    .join(Node, Node.id == SourceAnchor.paper_id)
                    .where(SourceLink.node_id == node_id, SourceAnchor.deleted == False, Node.deleted == False)
                    .order_by(SourceAnchor.created_at.desc()))]

    @r.post('/reading/candidates')
    def capture_candidates(data: NodeInput,paper_id:str|None=None):
        with ws.lock, ws.Session() as s:
            if paper_id and get_node(s,paper_id).kind!='paper':raise HTTPException(422,'需选择论文')
            matches = candidates(s, Entry(**data.model_dump(), key='capture'),paper_id if data.kind in ['mathematics','algorithm'] else None)
            for n in matches:
                n['review'] = state_dict(s.get(ReviewState, n['id'])) if n['kind'] == 'vocabulary' else None
                n['sources'] = [anchor_dict(s, ws, a, False) for a in s.scalars(select(SourceAnchor)
                    .join(SourceLink, SourceLink.anchor_id == SourceAnchor.id)
                    .where(SourceLink.node_id == n['id'], SourceAnchor.deleted == False))]
            return matches

    @r.post('/reading/capture', status_code=201)
    def capture(data: CaptureInput):
        with ws.lock, ws.Session.begin() as s:
            if data.node.kind=='vocabulary':raise HTTPException(410,'科研英语已并入英语高亮批注，不再创建独立词汇')
            old = None
            if data.mode != 'new':
                old = get_node(s, data.target_id)
                if old.kind != data.node.kind:
                    raise HTTPException(422, '目标知识类型不同')
                check_version(old, data.expected_version)
            a = get_anchor(s, data.anchor_id) if data.anchor_id else create_anchor(s, ws, data.anchor)
            if old and data.node.kind in ['mathematics','algorithm'] and old.scope_paper_id!=a.paper_id:
                raise HTTPException(422,'请在本篇知识库追加；全局整理在条目详情中操作')
            attachment = attachment_for(s, a.paper_id, a.attachment_id)
            if data.anchor_id:
                verify_file(ws, attachment, a.pdf_sha256)
            origin = {'paper': '论文原文摘录（解释需核对原文）', 'personal': '用户个人笔记', 'ai': 'AI 辅助解释（未经论文作者确认）', 'external': '外部参考资料'}[data.provenance]
            quote = '\n'.join('> ' + line for line in a.raw_text.splitlines())
            citation = f'\n\n### 原文出处 · PDF 第 {a.page} 页\n\n{quote}\n\n[返回论文原文 · 第 {a.page} 页](#source/{a.id})'
            incoming = data.node.model_copy(update={'markdown': '## ' + origin + '\n\n' + data.node.markdown + citation})
            if old and data.mode == 'append':
                value = merge_data(ws, old, incoming)
            else:
                value = incoming
                if old:
                    # Lifecycle and tags are edited in the ordinary detail view, not this quick form.
                    value = value.model_copy(update={'status':old.status,'tags':json.loads(old.tags_json)})
            n = save_node(s, ws, value, old,scope_paper_id=a.paper_id if value.kind in ['mathematics','algorithm'] else None)
            link_source(s, a, n.id)
            add_relation(s, n.id, a.paper_id, 'inspired_by' if n.kind == 'idea' else 'derived_from', '阅读时收集', f'PDF 第 {a.page} 页 · {a.id}')
            if data.annotation:
                save_annotation(s, ws, a, data.annotation)
            return {'node': node_dict(n, ws), 'source': anchor_dict(s, ws, a)}

    @r.get('/reading/incomplete-vocabulary')
    def incomplete():
        with ws.lock, ws.Session() as s:
            return [node_dict(n) for n in s.scalars(select(Node).where(Node.kind == 'vocabulary', Node.deleted == False)) if not eligible_vocabulary(n)]

    @r.get('/papers/{paper_id}/reading')
    def paper_reading(paper_id: str):
        with ws.lock, ws.Session() as s:
            if get_node(s, paper_id).kind != 'paper':
                raise HTTPException(422, '需要论文条目')
            anchors = list(s.scalars(select(SourceAnchor).where(SourceAnchor.paper_id == paper_id, SourceAnchor.deleted == False).order_by(SourceAnchor.page, SourceAnchor.created_at)))
            ids = set(s.scalars(select(SourceLink.node_id).where(SourceLink.anchor_id.in_([a.id for a in anchors]))))
            relations = list(s.scalars(select(Relation).where(or_(Relation.source == paper_id, Relation.target == paper_id))))
            ids.update(rel.target if rel.source == paper_id else rel.source for rel in relations)
            nodes = list(s.scalars(select(Node).where(or_(Node.id.in_(ids),Node.scope_paper_id==paper_id), Node.deleted == False,Node.kind!='vocabulary')))
            return {'sources': [anchor_dict(s, ws, a) for a in anchors], 'nodes': [node_dict(n) for n in nodes]}

    @r.post('/papers/{paper_id}/links')
    def paper_link(paper_id: str, data: LinkInput):
        with ws.lock, ws.Session.begin() as s:
            if get_node(s, paper_id).kind != 'paper':
                raise HTTPException(422, '需要论文条目')
            target=get_node(s,data.node_id)
            if target.scope_paper_id and target.scope_paper_id!=paper_id:raise HTTPException(422,'不能将另一篇论文的专属知识直接关联到本篇')
            add_relation(s, data.node_id, paper_id, 'related_to', '阅读面板手动关联')
            return {'linked': True}

    @r.delete('/papers/{paper_id}/links/{node_id}')
    def paper_unlink(paper_id: str, node_id: str):
        with ws.lock, ws.Session.begin() as s:
            get_node(s, paper_id)
            get_node(s, node_id)
            for link in s.scalars(select(SourceLink).join(SourceAnchor, SourceAnchor.id == SourceLink.anchor_id)
                    .where(SourceAnchor.paper_id == paper_id, SourceLink.node_id == node_id)):
                s.delete(link)
            for rel in s.scalars(select(Relation).where(or_(
                    (Relation.source == paper_id) & (Relation.target == node_id),
                    (Relation.target == paper_id) & (Relation.source == node_id)))):
                s.delete(rel)
            return {'unlinked': True, 'knowledge_preserved': True}

    @r.get('/papers/{paper_id}/reading-workspace')
    def workspace_get(paper_id: str):
        with ws.lock, ws.Session() as s:
            get_node(s, paper_id)
            state = s.get(PaperReadingState, paper_id)
            return json.loads(state.data_json) if state else ReadingWorkspaceInput().model_dump()

    @r.put('/papers/{paper_id}/reading-workspace')
    def workspace_save(paper_id: str, data: ReadingWorkspaceInput):
        with ws.lock, ws.Session.begin() as s:
            if get_node(s, paper_id).kind != 'paper':
                raise HTTPException(422, '需要论文条目')
            if data.attachment_id:
                attachment_for(s, paper_id, data.attachment_id)
            state = s.get(PaperReadingState, paper_id)
            if not state:
                state = PaperReadingState(paper_id=paper_id)
                s.add(state)
            state.data_json, state.updated_at = dumps(data.model_dump()), now()
            return data.model_dump()

    return r
