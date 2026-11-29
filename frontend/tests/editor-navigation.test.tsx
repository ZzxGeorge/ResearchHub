import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render} from '@testing-library/react';
import {MarkdownEditor} from '../src/MarkdownEditor';
afterEach(cleanup);
const text='# Summary\n\nA paragraph with **important** words.\n\n- First item\n- Second item\n\n$$\nJ=x^2\n$$\n\n```python\ndef f(x):\n    return x*x\n```\n\n[Internal](#node/existing)';
describe('bidirectional Markdown block navigation',()=>{
 it('locates a preview paragraph from the real source cursor, without changing content',()=>{
  const change=vi.fn();const view=render(<MarkdownEditor value={text} onChange={change}/>);
  const editor=view.getByLabelText('Markdown 编辑器') as HTMLTextAreaElement;
  editor.setSelectionRange(text.indexOf('important'),text.indexOf('important'));
  fireEvent.click(editor,{ctrlKey:true,button:0});
  expect(view.container.querySelector('.source-location')?.textContent).toContain('important words');
  expect(change).not.toHaveBeenCalled();expect(editor.value).toBe(text);
 });
 it('selects the corresponding source range from a preview list item',()=>{
  const view=render(<MarkdownEditor value={text} onChange={vi.fn()}/>);const editor=view.getByLabelText('Markdown 编辑器') as HTMLTextAreaElement;
  fireEvent.click(view.getByText('Second item'),{ctrlKey:true,button:0});
  expect(text.slice(editor.selectionStart,editor.selectionEnd)).toBe('- Second item');expect(document.activeElement).toBe(editor);
 });
 it('maps displayed math and highlighted code back to their fenced source blocks',()=>{
  const view=render(<MarkdownEditor value={text} onChange={vi.fn()}/>);const editor=view.getByLabelText('Markdown 编辑器') as HTMLTextAreaElement;
  fireEvent.click(view.container.querySelector('.katex-display')!,{ctrlKey:true,button:0});
  expect(text.slice(editor.selectionStart,editor.selectionEnd)).toContain('$$\nJ=x^2\n$$');
  fireEvent.click(view.container.querySelector('.hljs-keyword')!,{ctrlKey:true,button:0});
  expect(text.slice(editor.selectionStart,editor.selectionEnd)).toContain('```python\ndef f(x)');
 });
 it('keeps ordinary internal links working while Ctrl-click navigates to their source',()=>{
  const open=vi.fn();const view=render(<MarkdownEditor value={text} onChange={vi.fn()} onOpen={open}/>);const editor=view.getByLabelText('Markdown 编辑器') as HTMLTextAreaElement;
  fireEvent.click(view.getByText('Internal'),{ctrlKey:true,button:0});expect(open).not.toHaveBeenCalled();expect(text.slice(editor.selectionStart,editor.selectionEnd)).toContain('[Internal]');
  fireEvent.click(view.getByText('Internal'));expect(open).toHaveBeenCalledWith('existing');
 });
});
