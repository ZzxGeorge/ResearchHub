"""Virtual paper folders. Membership never copies or rewrites a paper's content."""
from typing import Literal
from fastapi import APIRouter, HTTPException, Query
from pydantic import Field, model_validator
from sqlalchemy import select, func
from .models import Node, PaperFolder, PaperFolderMembership, PaperFolderState
from .schemas import Strict, normalize
from .services import get_node, check_version
from .workspace import now, uid


class FolderInput(Strict):
    name: str = Field(min_length=1,max_length=100)
    description: str = Field(default='',max_length=2000)

    @model_validator(mode='after')
    def valid(self):
        self.name=self.name.strip()
        if not self.name:raise ValueError('文件夹名称不能为空')
        return self

class FolderUpdate(FolderInput):
    expected_version: int = Field(ge=1)

class MembershipInput(Strict):
    folder_ids: list[str] = Field(max_length=1000)
    expected_version: int = Field(ge=0)

    @model_validator(mode='after')
    def valid(self):
        if len(self.folder_ids)!=len(set(self.folder_ids)):raise ValueError('文件夹不能重复')
        return self

class MoveInput(Strict):
    paper_id: str
    direction: Literal['up','down']
    expected_version: int = Field(ge=1)


def get_folder(s,folder_id,deleted=False):
    folder=s.get(PaperFolder,folder_id)
    if not folder or folder.deleted!=deleted:raise HTTPException(404,'文件夹不存在或已在回收站')
    return folder

def folder_dict(folder,count=0):
    return {**{key:getattr(folder,key) for key in ['id','name','description','version','deleted','created_at','updated_at']},'count':count}

def check_name(s,name,excluding=None):
    existing=s.scalar(select(PaperFolder.id).where(PaperFolder.normalized_name==normalize(name),PaperFolder.deleted==False,PaperFolder.id!=excluding))
    if existing:raise HTTPException(409,'已有同名文件夹，请选择不同名称')

def bump_folder(folder):
    folder.version+=1;folder.updated_at=now()

def member_count(s,folder_id):
    return s.scalar(select(func.count()).select_from(PaperFolderMembership).join(Node,Node.id==PaperFolderMembership.paper_id).where(PaperFolderMembership.folder_id==folder_id,Node.kind=='paper',Node.deleted==False))

def touch_paper_folders(s,paper_id):
    # Trashing/restoring a paper changes the visible chain, so stale reorder UI must conflict.
    for folder in s.scalars(select(PaperFolder).join(PaperFolderMembership,PaperFolderMembership.folder_id==PaperFolder.id).where(PaperFolderMembership.paper_id==paper_id)):
        bump_folder(folder)

def bump_paper(s,paper_id):
    state=s.get(PaperFolderState,paper_id)
    if not state:state=PaperFolderState(paper_id=paper_id,version=0);s.add(state)
    state.version+=1

def membership_dict(s,paper_id):
    state=s.get(PaperFolderState,paper_id)
    folders=list(s.scalars(select(PaperFolder).join(PaperFolderMembership,PaperFolderMembership.folder_id==PaperFolder.id).where(PaperFolderMembership.paper_id==paper_id,PaperFolder.deleted==False).order_by(PaperFolder.normalized_name)))
    return {'paper_id':paper_id,'version':state.version if state else 0,'folder_ids':[f.id for f in folders]}

def folder_export(s):
    def rows(model):return [{col.name:getattr(row,col.name) for col in model.__table__.columns} for row in s.scalars(select(model))]
    return {'paper_folders_version':'1.0','paper_folders':rows(PaperFolder),'paper_folder_memberships':rows(PaperFolderMembership),'paper_folder_states':rows(PaperFolderState)}

def inherit_folders(s,source_id,target_id):
    """Manual paper merge keeps source memberships and carries missing links forward."""
    changed=False
    for member in s.scalars(select(PaperFolderMembership).where(PaperFolderMembership.paper_id==source_id)):
        if s.get(PaperFolderMembership,(member.folder_id,target_id)):continue
        s.add(PaperFolderMembership(folder_id=member.folder_id,paper_id=target_id,position=member.position,created_at=now()))
        bump_folder(s.get(PaperFolder,member.folder_id));changed=True
    if changed:bump_paper(s,target_id)


def folder_router(ws):
    router=APIRouter(prefix='/api')

    @router.get('/paper-folders')
    def folders(deleted:bool=False):
        with ws.lock,ws.Session() as s:
            counts=dict(s.execute(select(PaperFolderMembership.folder_id,func.count()).join(Node,Node.id==PaperFolderMembership.paper_id).where(Node.kind=='paper',Node.deleted==False).group_by(PaperFolderMembership.folder_id)).all())
            rows=s.scalars(select(PaperFolder).where(PaperFolder.deleted==deleted).order_by(PaperFolder.normalized_name)).all()
            classified=select(PaperFolderMembership.paper_id).join(PaperFolder,PaperFolder.id==PaperFolderMembership.folder_id).where(PaperFolder.deleted==False)
            total=s.scalar(select(func.count()).select_from(Node).where(Node.kind=='paper',Node.deleted==False))
            unfiled=s.scalar(select(func.count()).select_from(Node).where(Node.kind=='paper',Node.deleted==False,Node.id.not_in(classified)))
            return {'items':[folder_dict(f,counts.get(f.id,0)) for f in rows],'paper_count':total,'unfiled_count':unfiled}

    @router.post('/paper-folders',status_code=201)
    def create_folder(data:FolderInput):
        with ws.lock,ws.Session.begin() as s:
            check_name(s,data.name)
            folder=PaperFolder(id=uid(),name=data.name,normalized_name=normalize(data.name),description=data.description,version=1,deleted=False,created_at=now(),updated_at=now())
            s.add(folder);s.flush();return folder_dict(folder)

    @router.put('/paper-folders/{folder_id}')
    def update_folder(folder_id:str,data:FolderUpdate):
        with ws.lock,ws.Session.begin() as s:
            folder=get_folder(s,folder_id);check_version(folder,data.expected_version);check_name(s,data.name,folder.id)
            folder.name=data.name;folder.normalized_name=normalize(data.name);folder.description=data.description;bump_folder(folder)
            return folder_dict(folder,member_count(s,folder.id))

    @router.delete('/paper-folders/{folder_id}')
    def delete_folder(folder_id:str,expected_version:int=Query(ge=1)):
        with ws.lock,ws.Session.begin() as s:
            folder=get_folder(s,folder_id);check_version(folder,expected_version)
            folder.deleted=True;bump_folder(folder)
            for pid in s.scalars(select(PaperFolderMembership.paper_id).where(PaperFolderMembership.folder_id==folder_id)):bump_paper(s,pid)
            return {'deleted':True,'papers_preserved':True}

    @router.post('/paper-folders/{folder_id}/restore')
    def restore_folder(folder_id:str,expected_version:int=Query(ge=1)):
        with ws.lock,ws.Session.begin() as s:
            folder=get_folder(s,folder_id,True);check_version(folder,expected_version);check_name(s,folder.name,folder.id)
            folder.deleted=False;bump_folder(folder)
            for pid in s.scalars(select(PaperFolderMembership.paper_id).where(PaperFolderMembership.folder_id==folder_id)):bump_paper(s,pid)
            return folder_dict(folder,member_count(s,folder.id))

    @router.get('/papers/{paper_id}/folders')
    def paper_folders(paper_id:str):
        with ws.lock,ws.Session() as s:
            if get_node(s,paper_id).kind!='paper':raise HTTPException(422,'只有论文可以归入文献文件夹')
            return membership_dict(s,paper_id)

    @router.put('/papers/{paper_id}/folders')
    def assign_folders(paper_id:str,data:MembershipInput):
        with ws.lock,ws.Session.begin() as s:
            if get_node(s,paper_id).kind!='paper':raise HTTPException(422,'只有论文可以归入文献文件夹')
            current=membership_dict(s,paper_id)
            if current['version']!=data.expected_version:raise HTTPException(409,'文件夹归类已有更新，当前选择保留，请重新载入后核对')
            desired=set(data.folder_ids);before=set(current['folder_ids'])
            for fid in desired:get_folder(s,fid)
            for fid in before-desired:s.delete(s.get(PaperFolderMembership,(fid,paper_id)));bump_folder(s.get(PaperFolder,fid))
            for fid in desired-before:
                position=s.scalar(select(func.max(PaperFolderMembership.position)).where(PaperFolderMembership.folder_id==fid))
                s.add(PaperFolderMembership(folder_id=fid,paper_id=paper_id,position=0 if position is None else position+1,created_at=now()))
                bump_folder(s.get(PaperFolder,fid))
            if before!=desired:bump_paper(s,paper_id)
            s.flush();return membership_dict(s,paper_id)

    @router.post('/paper-folders/{folder_id}/move')
    def move_paper(folder_id:str,data:MoveInput):
        with ws.lock,ws.Session.begin() as s:
            folder=get_folder(s,folder_id);check_version(folder,data.expected_version)
            rows=list(s.scalars(select(PaperFolderMembership).join(Node,Node.id==PaperFolderMembership.paper_id).where(PaperFolderMembership.folder_id==folder_id,Node.kind=='paper',Node.deleted==False).order_by(PaperFolderMembership.position,PaperFolderMembership.created_at,PaperFolderMembership.paper_id)))
            index=next((i for i,m in enumerate(rows) if m.paper_id==data.paper_id),None)
            if index is None:raise HTTPException(404,'论文不在此文件夹中')
            target=index+(-1 if data.direction=='up' else 1)
            if 0<=target<len(rows):
                # Normalize once to handle positions retained during an earlier paper merge.
                ordered=list(rows);ordered[index],ordered[target]=ordered[target],ordered[index]
                for position,member in enumerate(ordered):member.position=position
                bump_folder(folder)
            return folder_dict(folder,len(rows))

    return router
