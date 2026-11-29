import {useRef,useState} from 'react';
import {Markdown} from './Markdown';

export type EditorMode='edit'|'split'|'preview';

/** Source offsets come from the Markdown syntax tree, including fenced code/math. */
export function MarkdownEditor({value,onChange,onCursor,onOpen,mode='split',label='Markdown 编辑器'}:{value:string;onChange:(text:string)=>void;onCursor?:(offset:number)=>void;onOpen?:(id:string)=>void;mode?:EditorMode;label?:string}){
 const source=useRef<HTMLTextAreaElement>(null),preview=useRef<HTMLDivElement>(null);
 const [located,setLocated]=useState(false);
 function locatePreview(offset:number){
  const container=preview.current;if(!container)return;
  const blocks=Array.from(container.querySelectorAll<HTMLElement>('[data-source-start]'));
  const containing=blocks.filter(el=>Number(el.dataset.sourceStart)<=offset&&Number(el.dataset.sourceEnd)>=offset);
  const el=containing.sort((a,b)=>(Number(a.dataset.sourceEnd)-Number(a.dataset.sourceStart))-(Number(b.dataset.sourceEnd)-Number(b.dataset.sourceStart)))[0]||blocks.filter(el=>Number(el.dataset.sourceStart)<=offset).at(-1)||blocks[0];
  if(!el)return;
  container.scrollTop+=el.getBoundingClientRect().top-container.getBoundingClientRect().top-24;
  container.querySelectorAll('.source-location').forEach(node=>node.classList.remove('source-location'));
  el.classList.add('source-location');setLocated(true);
 }
 function locateSource(offset:number,end:number){
  const editor=source.current;if(!editor)return;
  editor.focus({preventScroll:true});editor.setSelectionRange(offset,end);onCursor?.(offset);
  // A mirror accounts for line wrapping, tabs and the editor's actual font/width.
  const mirror=document.createElement('div'),style=getComputedStyle(editor);
  for(const key of ['fontFamily','fontSize','fontWeight','lineHeight','letterSpacing','padding','border','boxSizing','tabSize'] as const)mirror.style[key]=style[key];
  Object.assign(mirror.style,{position:'fixed',left:'-100000px',top:'0',width:editor.clientWidth+'px',height:'auto',whiteSpace:'pre-wrap',overflowWrap:'break-word',visibility:'hidden'});
  mirror.textContent=value.slice(0,offset);const marker=document.createElement('span');marker.textContent=value.slice(offset,offset+1)||'\u200b';mirror.append(marker);document.body.append(mirror);
  editor.scrollTop=Math.max(0,marker.offsetTop-editor.clientHeight/3);mirror.remove();setLocated(true);
 }
 return <div className={'editor markdown-editor '+mode} data-located={located||undefined}>
  {mode!=='preview'&&<textarea ref={source} aria-label={label} spellCheck={false} value={value} onChange={e=>onChange(e.target.value)} onSelect={e=>onCursor?.(e.currentTarget.selectionStart)} onBlur={e=>onCursor?.(e.currentTarget.selectionStart)} onClick={e=>{if((e.ctrlKey||e.metaKey)&&e.button===0){e.preventDefault();locatePreview(e.currentTarget.selectionStart);}}}/>}
  {mode!=='edit'&&<div ref={preview} className="markdown-preview" aria-label={label+'预览'} tabIndex={0}><Markdown text={value} onOpen={onOpen} onSourcePosition={locateSource}/>{!value&&<p className="muted editor-placeholder">开始记录你的理解。</p>}</div>}
 </div>;
}
