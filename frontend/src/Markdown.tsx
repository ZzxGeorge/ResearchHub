import {useEffect,useRef,useState} from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import rehypeHighlight from 'rehype-highlight';
import 'katex/dist/katex.min.css';
import 'highlight.js/styles/github-dark.css';
import {openSource} from './reading';

let initialized=false;
let renderQueue=Promise.resolve();
function Diagram({code}:{code:string}){
  const ref=useRef<HTMLDivElement>(null);const [error,setError]=useState('');
  useEffect(()=>{let live=true;renderQueue=renderQueue.then(async()=>{try{const {default:mermaid}=await import('mermaid');if(!initialized){mermaid.initialize({startOnLoad:false,securityLevel:'strict',theme:'neutral',suppressErrorRendering:true});initialized=true;}const {svg}=await mermaid.render('m'+crypto.randomUUID().replaceAll('-',''),code);if(live&&ref.current)ref.current.innerHTML=svg;}catch{if(live)setError('Mermaid 语法错误，请检查流程图代码。');}});return()=>{live=false;};},[code]);
  return <div className="diagram">{error?<pre>{error}{'\n'}{code}</pre>:<div ref={ref}/>}</div>;
}
// Attach real parser positions before KaTeX/highlighting replace their descendants.
function sourcePositions(){return (tree:any)=>{const visit=(node:any)=>{
  // KaTeX replaces the entire pre/code pair. Keep its source range on an outer block.
  if(node.children&&!node.properties?.className?.includes('math-source-block'))node.children=node.children.map((child:any)=>child.tagName==='pre'&&child.children?.some((code:any)=>code.properties?.className?.includes('math-display'))?{type:'element',tagName:'div',properties:{className:['math-source-block']},position:child.position,children:[child]}:child);
  if(node.type==='element'&&node.position&&['p','h1','h2','h3','h4','h5','h6','li','pre','table','blockquote','hr','div'].includes(node.tagName)){node.properties={...node.properties,'data-source-start':node.position.start.offset,'data-source-end':node.position.end.offset};}node.children?.forEach(visit);
 };visit(tree);};}
export function Markdown({text,onOpen,onSourcePosition}:{text:string;onOpen?:(id:string)=>void;onSourcePosition?:(start:number,end:number)=>void}){
  return <div className="markdown" onClickCapture={e=>{if(!onSourcePosition||!(e.ctrlKey||e.metaKey)||e.button!==0)return;const target=(e.target as Element).closest<HTMLElement>('[data-source-start]');if(!target||!e.currentTarget.contains(target))return;e.preventDefault();e.stopPropagation();onSourcePosition(Number(target.dataset.sourceStart),Number(target.dataset.sourceEnd));}}><ReactMarkdown remarkPlugins={[remarkGfm,remarkMath]} rehypePlugins={[sourcePositions,[rehypeKatex,{strict:false,trust:false}],rehypeHighlight]} components={{
    code:({className,children,node,...props})=>className?.includes('language-mermaid')?<Diagram code={String(children)}/>:<code className={className} {...props}>{children}</code>,
    a:({href,children})=>href?.startsWith('#source/')?<a href={href} onClick={e=>{e.preventDefault();openSource(href.slice(8));}}>{children}</a>:href?.startsWith('#node/')?<a href={href} onClick={e=>{e.preventDefault();onOpen?.(href.slice(6));}}>{children}</a>:<a href={href} target="_blank" rel="noopener noreferrer">{children}</a>,
    img:({src,alt})=>src?.startsWith('/api/attachments/')?<img src={src} alt={alt} loading="lazy"/>:<span className="muted">[外部图片未加载：{alt}，请上传本地附件]</span>
  }}>{text}</ReactMarkdown></div>;
}
