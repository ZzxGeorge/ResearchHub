import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,waitFor,within} from '@testing-library/react';
import {PaperFolderManager} from '../src/PaperFolders';
import {Collection} from '../src/Collection';
import {api,post} from '../src/api';
vi.mock('../src/api',()=>({api:vi.fn(),post:vi.fn()}));
const folders=[{id:'folder-a',name:'Chain A',description:'Start here',version:4,count:1,deleted:false},{id:'folder-b',name:'Topic B',description:'Related ideas',version:2,count:1,deleted:false}];
const papers=[{id:'paper-1',kind:'paper',title:'Public foundation',status:'reading',tags:[],metadata:{},version:1,updated_at:'2026-01-01',created_at:'2026-01-01',folders:folders.map(f=>({id:f.id,name:f.name}))},{id:'paper-2',kind:'paper',title:'Public extension',status:'to_read',tags:[],metadata:{},version:1,updated_at:'2026-01-01',created_at:'2026-01-01',folders:[{id:'folder-a',name:'Chain A'}]}];
function mockReads(){vi.mocked(api).mockImplementation(async(path,options)=>path==='/paper-folders'?{items:folders,paper_count:2,unfiled_count:0}:path.includes('deleted=true')?{items:[],paper_count:2,unfiled_count:0}:path==='/papers/paper-1/folders'?(options?{version:3,folder_ids:['folder-a','folder-b']}:{version:2,folder_ids:['folder-a']}):{items:papers,total:2});}
afterEach(()=>{cleanup();vi.clearAllMocks();});
describe('paper folders',()=>{
 it('checks multiple folders and saves one atomic membership update without editing the paper',async()=>{
  mockReads();const saved=vi.fn();const view=render(<PaperFolderManager paperId="paper-1" title="Public paper" onClose={vi.fn()} onSaved={saved} onError={vi.fn()}/>);
  const first=await view.findByLabelText(/Chain A/);expect((first as HTMLInputElement).checked).toBe(true);
  fireEvent.click(view.getByLabelText(/Topic B/));fireEvent.click(view.getByText('保存归类'));
  await waitFor(()=>expect(saved).toHaveBeenCalledOnce());
  const request=vi.mocked(api).mock.calls.find(([path,options])=>path==='/papers/paper-1/folders'&&options?.method==='PUT')!;
  expect(JSON.parse(String(request[1]?.body))).toEqual({folder_ids:['folder-a','folder-b'],expected_version:2});
  expect(vi.mocked(api).mock.calls.some(([path])=>path.startsWith('/nodes/'))).toBe(false);
 });
 it('keeps selected checkboxes visible on a stale membership conflict',async()=>{
  mockReads();const original=vi.mocked(api).getMockImplementation()!;vi.mocked(api).mockImplementation(async(path,options)=>{if(options?.method==='PUT')throw new Error('文件夹归类已有更新');return original(path,options);});
  const saved=vi.fn();const view=render(<PaperFolderManager paperId="paper-1" title="Public paper" onClose={vi.fn()} onSaved={saved} onError={vi.fn()}/>);
  await view.findByLabelText(/Chain A/);fireEvent.click(view.getByLabelText(/Topic B/));fireEvent.click(view.getByText('保存归类'));
  await view.findByRole('alert');expect((view.getByLabelText(/Topic B/) as HTMLInputElement).checked).toBe(true);expect(saved).not.toHaveBeenCalled();
 });
 it('filters by folder UUID and sends an optimistic move for that folder only',async()=>{
  mockReads();vi.mocked(post).mockResolvedValue({...folders[0],version:5});const view=render(<Collection kind="paper" epoch={0} onOpen={vi.fn()} onCreate={vi.fn()} onReview={vi.fn()} onError={vi.fn()}/>);
  const sidebar=view.getByLabelText('文献文件夹');fireEvent.click(await within(sidebar).findByRole('button',{name:/Chain A/}));
  await waitFor(()=>expect(vi.mocked(api).mock.calls.some(([path])=>path.includes('folder_id=folder-a')&&path.includes('sort=folder'))).toBe(true));
  fireEvent.click(await view.findByLabelText('上移「Public extension」'));
  await waitFor(()=>expect(post).toHaveBeenCalledWith('/paper-folders/folder-a/move',{paper_id:'paper-2',direction:'up',expected_version:4}));
  expect(vi.mocked(post).mock.calls.some(([path])=>path.includes('folder-b'))).toBe(false);
 });
 it('creates a new folder and selects it while retaining existing choices',async()=>{
  mockReads();vi.mocked(post).mockResolvedValue({id:'new-folder',name:'New chain',description:'',version:1,deleted:false,count:0});const view=render(<PaperFolderManager paperId="paper-1" title="Public paper" onClose={vi.fn()} onSaved={vi.fn()} onError={vi.fn()}/>);
  await view.findByLabelText(/Chain A/);fireEvent.change(view.getByLabelText('新文件夹名称'),{target:{value:'New chain'}});fireEvent.click(view.getByText('新建并勾选'));
  const created=await view.findByLabelText(/New chain/);expect((created as HTMLInputElement).checked).toBe(true);expect((view.getByLabelText(/Chain A/) as HTMLInputElement).checked).toBe(true);
 });
});
