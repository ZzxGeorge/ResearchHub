import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,waitFor} from '@testing-library/react';
import {KnowledgeLibrary} from '../src/KnowledgeLibrary';
import {defaultReading,makeCapture,type Source} from '../src/reading';
import {api,post} from '../src/api';
import type {Node} from '../src/types';
vi.mock('../src/api',()=>({api:vi.fn(),post:vi.fn()}));
vi.mock('../src/desktop',()=>({desktop:undefined}));
const source={id:'anchor-1',paper_id:'paper-1',paper_title:'Public paper',attachment_id:'pdf-1',pdf_sha256:'a'.repeat(64),page:2,rects:[{page:2,rect:[1,2,3,4]}],raw_text:'Jacobian definition',cleaned_text:'Jacobian definition',context:'',notes:'',section:'',printed_page:'',nodes:[],annotation:{id:'ann-1',version:3,category:'mathematics',color:'#b6a0ce',label:'Theory',markdown:'Original explanation'}} as unknown as Source;
const data={items:[{id:'ann-1',source_id:'anchor-1',type:'annotation',kind:'mathematics',title:'Jacobian definition',status:'annotation',tags:['Theory'],sources:[{id:'paper-1',title:'Public paper'}],excerpt:'Original explanation',updated_at:'2026-01-01'}],papers:[{id:'paper-1',title:'Public paper'}],total:1};
function setup(resolvedSource=source){vi.mocked(api).mockImplementation(async(path,options)=>path.startsWith('/reading/library?')?data:path.startsWith('/sources/')?resolvedSource:options?{}:defaultReading);return render(<KnowledgeLibrary kind="mathematics" epoch={0} onOpen={vi.fn()} onCreate={vi.fn()} onChanged={vi.fn()} guard={{current:null}} onError={vi.fn()}/>);}
afterEach(()=>{cleanup();vi.clearAllMocks();localStorage.clear();});
describe('source-filtered Hub annotation editing',()=>{
 it('filters by the paper UUID and edits the same annotation in the library window',async()=>{
  vi.mocked(post).mockResolvedValue({...source,annotation:{...source.annotation,version:4,markdown:'Revised explanation'}});
  const view=setup();await waitFor(()=>expect(view.getByText('Jacobian definition')).toBeTruthy());
  fireEvent.change(view.getByLabelText('论文来源筛选'),{target:{value:'paper-1'}});
  await waitFor(()=>expect(vi.mocked(api).mock.calls.some(([path])=>path.includes('paper_id=paper-1')&&path.includes('origin=paper'))).toBe(true));
  fireEvent.click(view.getByText('编辑批注'));
  const editor=await view.findByLabelText('批注 Markdown 编辑器') as HTMLTextAreaElement;expect(editor.value).toBe('Original explanation');
  fireEvent.change(editor,{target:{value:'Revised explanation'}});fireEvent.click(view.getByText('保存批注'));
  await waitFor(()=>expect(post).toHaveBeenCalledWith('/reading/annotate',expect.objectContaining({anchor_id:'anchor-1',annotation:expect.objectContaining({expected_version:3,markdown:'Revised explanation'})})));
  await waitFor(()=>expect(view.queryByRole('dialog')).toBeNull());
  expect(vi.mocked(api).mock.calls.some(([path,options])=>path==='/nodes/paper-1'&&!!options)).toBe(false);
 });
 it('recovers a different unsaved annotation draft instead of overwriting it from a library click',async()=>{
  const draft=makeCapture(source,'highlight','Public paper',{...source,id:'another-anchor',annotation:{...source.annotation!,markdown:'Irreplaceable draft'}});
  localStorage.setItem('rh-capture-paper-1',JSON.stringify({...defaultReading,draft}));
  const view=setup({...source,nodes:[{id:'different-node',kind:'mathematics',title:'Different saved knowledge'} as Node]});await waitFor(()=>expect(view.getByText('编辑批注')).toBeTruthy());fireEvent.click(view.getByText('编辑批注'));
  const editor=await view.findByLabelText('批注 Markdown 编辑器') as HTMLTextAreaElement;expect(editor.value).toBe('Irreplaceable draft');
  expect(await view.findByText(/另一份未保存批注草稿/)).toBeTruthy();expect(view.queryByText('Different saved knowledge · 数学知识库')).toBeNull();
 });
});
