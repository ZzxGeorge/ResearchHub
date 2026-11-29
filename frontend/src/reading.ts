import type {Kind,Node} from './types';

export type PageRect={page:number;rect:[number,number,number,number]};
export type SelectionSource={paper_id:string;attachment_id:string;pdf_sha256:string;page:number;raw_text:string;cleaned_text:string;context:string;section:string;printed_page:string;notes:string;rects:PageRect[]};
export type AnnotationCategory='important'|'english'|'mathematics'|'algorithm'|'conclusion'|'question'|'idea'|'custom';
export type Annotation={id:string;anchor_id:string;color:string;label:string;category?:AnnotationCategory;provenance?:'personal'|'ai'|'paper'|'external';markdown:string;version:number;created_at:string;updated_at:string};
export type Source=SelectionSource&{id:string;version:number;paper_title:string;available:boolean;created_at:string;updated_at:string;annotation:Annotation|null;annotation_revision?:number;nodes:Node[];navigation?:string};
export type CaptureAction=Exclude<Kind,'paper'|'vocabulary'>|'english'|'highlight'|'prompt';
export type CaptureDraft={selection:SelectionSource;anchor_id?:string;action:CaptureAction;category?:AnnotationCategory;add_to_note?:boolean;title:string;status?:string;tags?:string[];metadata:Node['metadata'];markdown:string;provenance:'personal'|'ai'|'paper'|'external';target_id:string;target_version:number;mode:'new'|'append'|'edit';color:string;label:string;annotation_version:number;insertion:string;prompt_mode:string;prompt:string};
export type ReadingWorkspace={mode:'note'|'pdf'|'split';split_width:number;panel_tab:string;selected_anchor:string;selected_node:string;attachment_id:string;draft:CaptureDraft|null};
export const defaultReading:ReadingWorkspace={mode:'note',split_width:55,panel_tab:'annotations',selected_anchor:'',selected_node:'',attachment_id:'',draft:null};
export const highlightColors=[['#e6cb73','重要内容与笔记'],['#e6b58b','英语批注'],['#8db9da','算法与方法'],['#a3c7a0','关键结论'],['#b6a0ce','数学与理论'],['#df9d9f','疑问']];
export const annotationCategories:[AnnotationCategory,string,string][]=[['important','重点笔记','#e6cb73'],['english','英语批注','#e6b58b'],['algorithm','算法与方法','#8db9da'],['conclusion','关键结论','#a3c7a0'],['mathematics','数学与理论','#b6a0ce'],['question','疑问','#df9d9f'],['idea','科研想法','#e5b474'],['custom','自定义','#c7bd9c']];
export const captureNames:Record<CaptureAction,string>={mathematics:'数学批注',algorithm:'算法批注',idea:'科研想法批注',question:'问题批注',highlight:'重点笔记',english:'英语批注',prompt:'ChatGPT 提问'};
export const annotationLibrary=(category?:string)=>category==='english'?'仅论文英语批注':category==='mathematics'?'数学知识库':category==='algorithm'?'算法知识库':category==='idea'?'科研想法':category==='question'?'待办与问题':'阅读笔记';
export function cleanSelection(text:string){return text.replace(/\u00ad/g,'').replace(/([\p{L}])-\s*\r?\n\s*(?=[\p{Ll}])/gu,'$1').replace(/\s+/g,' ').trim();}
export function pdfRect(points:number[]):[number,number,number,number]{return [Math.min(points[0],points[2]),Math.min(points[1],points[3]),Math.max(points[0],points[2]),Math.max(points[1],points[3])];}
export const promptModes=[['vocabulary','英文词汇解释'],['sentence','英文句子理解'],['mathematics','数学公式与理论'],['algorithm','算法原理'],['research','科研思考'],['custom','自定义问题']];
const instructions:Record<string,string>={vocabulary:'请解释这段内容中影响理解的英文生词、短语和专业术语，给出语境中的含义。暂时不要直接翻译整段内容。',sentence:'请解释这段英文的句子结构、关键表达和逻辑关系，帮助我理解原文。必要时再提供中文解释。',mathematics:'请结合论文上下文解释所选数学公式的符号、含义、推导过程、成立条件及在算法中的作用。',algorithm:'请解释这段内容所涉及的算法原理、模块关系、设计动机以及它在完整训练流程中的作用。',research:'请分析这段论文内容所涉及的关键假设、可能的局限性以及对机器人学习研究的启发。',custom:'我的问题：\n'};
export function readingPrompt(paper:string,source:SelectionSource,mode:string){const pages=[...new Set(source.rects.map(r=>r.page))].join('、');return `论文：${paper}\n位置：PDF 第 ${pages} 页${source.section?' · '+source.section:''}\n\n原文：\n${source.cleaned_text}\n${source.context?'\n可确认的页面上下文：\n'+source.context+'\n':''}\n${instructions[mode]||instructions.custom}\n\n请区分论文原文、你的推断与外部知识；信息不足时明确说明。`;}
export function sourceMarkdown(source:SelectionSource,id:string,explanation:string,provenance:string){const label={personal:'我的理解',ai:'AI 辅助解释（需核对）',paper:'论文原文摘录',external:'外部参考资料'}[provenance]||'我的理解';return `\n\n${source.raw_text.split(/\r?\n/).map(s=>'> '+s).join('\n')}\n\n来源：[PDF 第 ${[...new Set(source.rects.map(r=>r.page))].join('、')} 页](#source/${id})${source.section?' · '+source.section:''}\n\n**${label}：**\n\n${explanation}\n`;}
/** Insert against the latest editor body, retaining all unsaved edits. */
export function insertExcerpt(body:string,addition:string,cursor:number,heading:string){
 let index=Math.min(Math.max(cursor,0),body.length);
 if(heading&&heading!=='cursor'){const lines=body.split('\n');let offset=0,found=false;for(const line of lines){if(found&&/^#{1,6}\s/.test(line)){index=offset;break;}offset+=line.length+1;if(line===heading){index=body.length;found=true;}}}
 return body.slice(0,index)+addition+body.slice(index);
}
function selectionInput(s:SelectionSource):SelectionSource{return {paper_id:s.paper_id,attachment_id:s.attachment_id,pdf_sha256:s.pdf_sha256,page:s.page,raw_text:s.raw_text,cleaned_text:s.cleaned_text,context:s.context||'',section:s.section||'',printed_page:s.printed_page||'',notes:s.notes||'',rects:s.rects};}
export function makeCapture(selection:SelectionSource,action:CaptureAction|'note'|'vocabulary',paper:string,source?:Source):CaptureDraft{
 const category=source?.annotation?.category||(action==='english'||action==='vocabulary'?'english':['mathematics','algorithm','idea','question'].includes(action)?action as AnnotationCategory:'important');
 const preset=annotationCategories.find(c=>c[0]===category)!;
 return {selection:selectionInput(selection),anchor_id:source?.id,action:action==='prompt'?'prompt':'highlight',category,add_to_note:false,title:selection.cleaned_text.slice(0,100),metadata:{},markdown:source?.annotation?.markdown||'',provenance:source?.annotation?.provenance||'personal',target_id:'',target_version:0,mode:'new',color:source?.annotation?.color||preset[2],label:source?.annotation?.label||preset[1],annotation_version:source?.annotation_revision||source?.annotation?.version||0,insertion:'cursor',prompt_mode:'vocabulary',prompt:readingPrompt(paper,selection,'vocabulary')};
}
/** Normalize both workspace and native-cache drafts without losing legacy text. */
export function normalizeReadingState(value:ReadingWorkspace):ReadingWorkspace{
 const next={...defaultReading,...value};if(['notes','vocabulary'].includes(next.panel_tab))next.panel_tab='annotations';
 if(next.draft){const d={...next.draft},action=String(d.action);
  if(action==='vocabulary'){d.anchor_id=undefined;d.annotation_version=0;d.selection=selectionInput(d.selection);d.action='highlight';d.category='english';d.color='#e6b58b';d.label='英语批注';d.add_to_note=false;d.markdown=[d.markdown,'## 旧词汇草稿字段（保留）','```json',JSON.stringify(d.metadata,null,2),'```'].filter(Boolean).join('\n\n');}
  if(action==='note'){d.action='highlight';d.category='important';d.label='重点笔记';}
  if(['mathematics','algorithm','idea','question'].includes(action)){
   d.action='highlight';d.category=action as AnnotationCategory;
   // Previous capture forms had extra structured fields; retain them as text once.
   if(Object.keys(d.metadata||{}).length)d.markdown=[d.markdown,'## 旧录入字段（保留）','```json',JSON.stringify(d.metadata,null,2),'```'].join('\n\n');
  }
  d.add_to_note=false;
  next.draft=d;
 }
 return next;
}
export function openSource(id:string){window.dispatchEvent(new CustomEvent('rh-open-source',{detail:id}));}
