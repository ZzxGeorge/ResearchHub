import {useRef,useState} from 'react';
import {X,Copy,Save} from 'lucide-react';
import {post} from './api';
import {MarkdownEditor,type EditorMode} from './MarkdownEditor';
import {type CaptureDraft,type Source,annotationCategories,annotationLibrary,promptModes,readingPrompt} from './reading';
import {type Node,names} from './types';

export function CapturePanel({draft,paperTitle,linkedNodes=[],onOpen,onUpdate,onClose,onDiscard,onBusy,onSaved,onError}:{draft:CaptureDraft;paperTitle:string;linkedNodes?:Node[];onOpen?:(id:string)=>void;onUpdate:(d:CaptureDraft)=>void;onClose:()=>void;onDiscard:()=>void;onBusy?:(busy:boolean)=>void;onSaved:(s:Source)=>void;onError:(e:unknown)=>void}){
 const [busy,setBusy]=useState(false),[message,setMessage]=useState(''),[mode,setMode]=useState<EditorMode>('split');
 const saving=useRef(false);
 const change=(values:Partial<CaptureDraft>)=>onUpdate({...draft,...values,add_to_note:false});
 async function save(){if(saving.current)return;saving.current=true;setBusy(true);onBusy?.(true);setMessage('');try{
  if(draft.action==='prompt'){await navigator.clipboard.writeText(draft.prompt);setMessage('已复制，可粘贴到你的 ChatGPT 阅读对话。');return;}
  const sourceArg=draft.anchor_id?{anchor_id:draft.anchor_id}:{anchor:draft.selection};
  const source=await post<Source>('/reading/annotate',{...sourceArg,annotation:{color:draft.color,label:draft.label,category:draft.category||'important',provenance:draft.provenance,markdown:draft.markdown,expected_version:draft.annotation_version}});
  onSaved(source);
 }catch(e){onError(e);}finally{saving.current=false;setBusy(false);onBusy?.(false);}}
 return <section role="dialog" aria-modal="false" className="capture-panel annotation-window" aria-label="独立 Markdown 批注窗" onKeyDown={e=>{if((e.ctrlKey||e.metaKey)&&e.key==='s'){e.preventDefault();e.stopPropagation();void save();}if(e.key==='Escape'&&!busy){e.stopPropagation();onClose();}}}><header><div><small>{paperTitle} · PDF 第 {draft.selection.page} 页</small><h3>{draft.action==='prompt'?'ChatGPT 提问':draft.category==='english'?'英语批注':'独立 Markdown 笔记'}</h3></div><button className="icon-button" title="收起并保留草稿" disabled={busy} onClick={onClose}><X size={18}/></button></header>
 <div className="capture-scroll"><fieldset disabled={busy} className="capture-fields">
 <p className="muted small">{draft.action==='prompt'?'仅复制提问，由你决定发送。':'保存到：'+annotationLibrary(draft.category)+(draft.category==='english'?'':' · 自动标记论文来源')+'。独立保存，不写入论文总结。草稿自动保留。'}</p>
 <details className="source-extraction"><summary>原文 · 第 {[...new Set(draft.selection.rects.map(r=>r.page))].join('、')} 页</summary><blockquote>{draft.selection.raw_text}</blockquote>{draft.selection.context&&<p>{draft.selection.context}</p>}{draft.anchor_id&&<p className="small muted">原文坐标与文件版本保留。</p>}</details>
 {linkedNodes.length>0&&onOpen&&<details><summary>关联的独立知识笔记</summary>{linkedNodes.filter(n=>n.kind!=='paper'&&n.kind!=='vocabulary').map(n=><button key={n.id} className="ghost" disabled={busy} onClick={()=>onOpen(n.id)}>{n.title} · {names[n.kind]}</button>)}</details>}
 {draft.action==='prompt'?<><label>提问模式<select value={draft.prompt_mode} onChange={e=>change({prompt_mode:e.target.value,prompt:readingPrompt(paperTitle,draft.selection,e.target.value)})}>{promptModes.map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label><label>提问预览（可编辑）<textarea className="capture-body" value={draft.prompt} onChange={e=>change({prompt:e.target.value})}/></label><a href="https://chatgpt.com/" target="_blank" rel="noreferrer">在系统浏览器打开 ChatGPT</a></>:<>
 <div className="annotation-options"><label>批注分类<select value={draft.category||'important'} onChange={e=>{const preset=annotationCategories.find(c=>c[0]===e.target.value)!;change({category:preset[0],label:preset[1]});}}>{annotationCategories.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label><label>高亮颜色<input aria-label="自定义高亮颜色" type="color" value={draft.color} onChange={e=>change({color:e.target.value})}/></label></div>
 <label>批注标签<input value={draft.label} onChange={e=>change({label:e.target.value})}/></label>
 <label>内容来源<select value={draft.provenance} onChange={e=>change({provenance:e.target.value as CaptureDraft['provenance']})}><option value="personal">个人笔记 / 我的理解</option><option value="ai">AI 辅助解释</option><option value="paper">论文原文</option><option value="external">外部参考</option></select></label>
 <div className="editor-toolbar"><strong>Markdown / LaTeX</strong><div className="segmented">{([['edit','源码'],['split','分栏'],['preview','预览']] as const).map(([key,label])=><button key={key} className={mode===key?'active':''} onClick={()=>setMode(key)}>{label}</button>)}</div></div>
 <MarkdownEditor label="批注 Markdown 编辑器" value={draft.markdown} onChange={markdown=>change({markdown})} mode={mode}/>
 <p className="small muted">分栏时 Ctrl+左键点击，在源码与预览之间定位段落。</p>
 </>}
 {message&&<p role="status" className="notice">{message}</p>}</fieldset></div>
 <footer><button className="ghost" disabled={busy} onClick={onClose}>收起草稿</button><button className="ghost" disabled={busy} onClick={()=>{if(confirm('舍弃当前批注草稿？已保存内容保留。'))onDiscard();}}>舍弃草稿</button><button disabled={busy} onClick={()=>void save()}>{draft.action==='prompt'?<Copy size={15}/>:<Save size={15}/>} {busy?'保存中…':draft.action==='prompt'?'复制提问':'保存批注'}</button></footer></section>;
}
