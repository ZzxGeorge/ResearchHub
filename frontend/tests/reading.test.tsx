import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,waitFor} from '@testing-library/react';
import {normalizeReadingState,defaultReading,cleanSelection,insertExcerpt,sourceMarkdown,readingPrompt,pdfRect,makeCapture,type SelectionSource,type Source} from '../src/reading';
import {Detail} from '../src/Detail';
import type {Node} from '../src/types';
import {api,post} from '../src/api';

const fixture=vi.hoisted(()=>({paper_id:'11111111-1111-1111-1111-111111111111',attachment_id:'22222222-2222-2222-2222-222222222222',pdf_sha256:'a'.repeat(64),page:4,raw_text:'A learned differentiable model.',cleaned_text:'A learned differentiable model.',context:'',section:'',printed_page:'',notes:'',rects:[{page:4,rect:[72,400,250,414] as [number,number,number,number]}]}));
vi.mock('../src/api',()=>({api:vi.fn(),post:vi.fn(),download:vi.fn()}));
vi.mock('../src/desktop',()=>({desktop:undefined}));
vi.mock('../src/Markdown',()=>({Markdown:({text}:{text:string})=><div>{text}</div>}));
vi.mock('../src/PdfViewer',()=>({PdfViewer:({onCapture,onSelectSource,sources}:{onCapture:(s:SelectionSource,a:string)=>void;onSelectSource:(s:Source)=>void;sources:Source[]})=><><button onClick={()=>onCapture(fixture,'highlight')}>选文添加独立批注</button>{sources[0]&&<button onClick={()=>onSelectSource(sources[0])}>打开已有亮块</button>}</>}));
afterEach(()=>{cleanup();vi.clearAllMocks();localStorage.clear();});
describe('reading text, citations and prompts',()=>{
 it('retains a raw source while cleaning line hyphens, soft hyphens and spacing',()=>{const raw='A differen-\ntiable  world\nmodel\u00ad.';expect(cleanSelection(raw)).toBe('A differentiable world model.');expect(raw).toContain('-\n');expect(cleanSelection('model-based control')).toBe('model-based control');});
 it('keeps separate line and cross-page rectangles and normalizes either axis order',()=>{expect(pdfRect([300,700,100,50])).toEqual([100,50,300,700]);const source={...fixture,rects:[...fixture.rects,{page:5,rect:[20,30,40,50] as [number,number,number,number]}]};const prompt=readingPrompt('Paper title',source,'sentence');expect(prompt).toContain('第 4、5 页');expect(source.rects).toHaveLength(2);});
 it('creates six distinct editable prompts with accurate sources and no fabricated section',()=>{for(const mode of ['vocabulary','sentence','mathematics','algorithm','research','custom']){const prompt=readingPrompt('Actual paper',fixture,mode);expect(prompt).toContain('Actual paper');expect(prompt).toContain('PDF 第 4 页');expect(prompt).toContain(fixture.cleaned_text);expect(prompt).not.toContain('Introduction');}expect(readingPrompt('P',fixture,'vocabulary')).toContain('暂时不要直接翻译');});
 it('makes exported excerpts readable outside the app and labels AI explanations',()=>{const md=sourceMarkdown(fixture,'anchor-id','My explanation','ai');expect(md).toContain('> '+fixture.raw_text);expect(md).toContain('[PDF 第 4 页](#source/anchor-id)');expect(md).toContain('AI 辅助解释（需核对）');expect(md).not.toContain('论文作者结论');});
 it('inserts into the latest draft at a cursor or heading without replacing other sections',()=>{const body='## One\n\nUnsaved edits\n\n## Two\n\nKeep this';expect(insertExcerpt(body,'EXCERPT',body.indexOf('Unsaved'),'cursor')).toContain('EXCERPTUnsaved edits');const result=insertExcerpt(body,'EXCERPT\n',0,'## One');expect(result).toContain('Unsaved edits\n\nEXCERPT\n## Two');expect(result).toContain('Keep this');});
 it('upgrades legacy word drafts from native caches without dropping explanations',()=>{const old={...defaultReading,panel_tab:'vocabulary',draft:{...makeCapture(fixture,'highlight','Paper'),action:'vocabulary',anchor_id:'retired-source',metadata:{meaning:'后验',priority:5},markdown:'Handwritten explanation'}};const next=normalizeReadingState(old as any);expect(next.panel_tab).toBe('annotations');expect(next.draft?.category).toBe('english');expect(next.draft?.anchor_id).toBeUndefined();expect(next.draft?.selection.rects).toEqual(fixture.rects);expect(next.draft?.markdown).toContain('Handwritten explanation');expect(next.draft?.markdown).toContain('后验');expect(next.draft?.add_to_note).toBe(false);});
 it('keeps all highlights independent of the paper summary',()=>{expect(makeCapture(fixture,'highlight','Paper').add_to_note).toBe(false);const english=makeCapture(fixture,'english','Paper');expect(english.action).toBe('highlight');expect(english.category).toBe('english');expect(english.add_to_note).toBe(false);});
 it('retains annotation revision when recreating a deleted highlight',()=>{expect(makeCapture(fixture,'highlight','Paper',{id:'anchor',annotation:null,annotation_revision:4} as Source).annotation_version).toBe(4);});
 it('normalizes math capture drafts once and keeps structured fields without enabling summary insertion',()=>{const state={...defaultReading,draft:{...makeCapture(fixture,'highlight','Paper'),action:'mathematics',add_to_note:true,metadata:{application:'Public context'},markdown:'Unsaved derivation'}};const normalized=normalizeReadingState(state as any);expect(normalized.draft?.category).toBe('mathematics');expect(normalized.draft?.add_to_note).toBe(false);expect(normalized.draft?.markdown).toContain('Public context');expect(normalizeReadingState(normalized).draft?.markdown).toBe(normalized.draft?.markdown);expect(makeCapture(fixture,'algorithm','P').category).toBe('algorithm');});
});

describe('paper editor and reading capture integration',()=>{
 it('opens the existing Markdown when a PDF side marker is clicked and retains its optimistic version',async()=>{
  const source={...fixture,id:'existing-anchor',nodes:[],annotation:{id:'existing-annotation',category:'mathematics',color:'#b6a0ce',label:'Theory',version:2,markdown:'Saved derivation'},version:1,paper_title:'Paper',available:true};
  const node:Node={id:fixture.paper_id,kind:'paper',title:'Paper',status:'reading',tags:[],metadata:{},version:1,created_at:'2026-01-01',updated_at:'2026-01-01',markdown:'Summary only',attachments:[{id:fixture.attachment_id,media_type:'application/pdf',name:'Public.pdf',size:100,sha256:fixture.pdf_sha256}],relations:[]};
  vi.mocked(api).mockImplementation(async(path,opts)=>path.endsWith('reading-workspace')?(opts?{}:{...defaultReading,mode:'split',attachment_id:fixture.attachment_id}):path.endsWith('/reading')?{sources:[source],nodes:[]}:path==='/categories'||path.endsWith('/sources')?[]:path==='/nodes/'+node.id?node:{items:[]});
  vi.mocked(post).mockResolvedValue(source);
  const view=render(<Detail initial={node} onOpen={vi.fn()} onBack={vi.fn()} onChanged={vi.fn()} onError={vi.fn()} guard={{current:null}}/>);
  fireEvent.click(await view.findByText('打开已有亮块'));
  const editor=await view.findByLabelText('批注 Markdown 编辑器') as HTMLTextAreaElement;expect(editor.value).toBe('Saved derivation');
  fireEvent.change(editor,{target:{value:'Updated derivation'}});fireEvent.keyDown(editor,{ctrlKey:true,key:'s'});
  await waitFor(()=>expect(post).toHaveBeenCalledWith('/reading/annotate',expect.objectContaining({anchor_id:'existing-anchor',annotation:expect.objectContaining({expected_version:2,markdown:'Updated derivation'})})));
  expect((view.getByLabelText('Markdown 编辑器') as HTMLTextAreaElement).value).toBe('Summary only');
 });
 it('saves a standalone annotation without changing the unsaved summary and leaves the reader mounted',async()=>{
  const node:Node={id:fixture.paper_id,kind:'paper',title:'Paper',status:'reading',tags:[],metadata:{},version:1,created_at:'2026-01-01',updated_at:'2026-01-01',markdown:'## Notes\n\nOriginal',attachments:[{id:fixture.attachment_id,media_type:'application/pdf',name:'Paper.pdf',size:100,sha256:fixture.pdf_sha256}],relations:[]};
  const source={...fixture,id:'anchor-id',nodes:[],annotation:null,version:1,paper_title:'Paper',available:true};
  vi.mocked(api).mockImplementation(async(path,opts)=>{
   if(path.endsWith('reading-workspace'))return opts?{}:{mode:'split',split_width:55,panel_tab:'notes',selected_anchor:'',selected_node:'',attachment_id:fixture.attachment_id,draft:null};
   if(path==='/categories'||path.endsWith('/sources'))return [];
   if(path.endsWith('/reading'))return {sources:[],nodes:[]};
   if(path==='/sources/anchor-id')return source;
   if(path==='/nodes/'+node.id)return {...node,version:opts?2:1};
   return {items:[]};
  });
  vi.mocked(post).mockImplementation(async(path)=>path==='/reading/annotate'?source:{});
  const view=render(<Detail initial={node} onOpen={vi.fn()} onBack={vi.fn()} onChanged={vi.fn()} onError={vi.fn()} guard={{current:null}}/>);
  await waitFor(()=>expect(view.getByText('选文添加独立批注')).toBeTruthy());
  const editor=view.getByLabelText('Markdown 编辑器') as HTMLTextAreaElement;
  fireEvent.change(editor,{target:{value:'## Notes\n\nUnsaved handwritten explanation'}});editor.setSelectionRange(editor.value.length,editor.value.length);fireEvent.select(editor);
  fireEvent.click(view.getByText('选文添加独立批注'));
  fireEvent.change(view.getByLabelText('批注 Markdown 编辑器'),{target:{value:'Additional understanding'}});
  fireEvent.click(view.container.querySelector('.capture-panel footer button:last-child')!);
  await waitFor(()=>expect(vi.mocked(post)).toHaveBeenCalled());
  expect(vi.mocked(post).mock.calls.some(([path,value])=>path==='/reading/annotate'&&!(value as any).add_to_note&&(value as any).annotation.category==='important'&&(value as any).annotation.markdown==='Additional understanding')).toBe(true);
  expect(editor.value).toContain('Unsaved handwritten explanation');expect(editor.value).not.toContain('Additional understanding');expect(editor.value).not.toContain('#source/');expect(view.getByText('选文添加独立批注')).toBeTruthy();
 });
});
