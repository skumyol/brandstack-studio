"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowLeft, Download, LockKeyhole } from "lucide-react";
import { api, ChatMessageOut, ChatThread, OutputDocument, Project, SourceMaterialOut, WorkflowStep } from "@/lib/api";
import { TopNav } from "@/components/TopNav";
import { MarkdownText } from "./MarkdownText";
import { ClientFeedbackPanel } from "./ClientFeedbackPanel";
import { DecisionLogPanel } from "./DecisionLogPanel";

const statusLabels:Record<string,string>={draft:'Draft',reviewed:'In review',approved:'Approved',rejected:'Changes requested',used_in_deck:'In deck',active:'Current',in_progress:'In progress',blocked:'Upcoming',completed:'Complete',skipped:'Skipped',not_started:'Ready'};
const ignoreCount=(_count:number|null)=>{};
type View='directions'|'brief'|'conversations'|'feedback'|'sources'|'decisions';
function useReadingData<T>(path:string,enabled:boolean,revision:number){
 const [data,setData]=useState<T|null>(null),[loading,setLoading]=useState(false),[error,setError]=useState('');
 useEffect(()=>{if(!enabled)return;let cancelled=false;setLoading(true);setError('');
  api<T>(path).then(result=>{if(!cancelled)setData(result);}).catch(reason=>{if(!cancelled)setError(reason instanceof Error?reason.message:'Could not load this part of the project.');}).finally(()=>{if(!cancelled)setLoading(false);});
  return()=>{cancelled=true;};
 },[path,enabled,revision]);
 return{data,loading,error};
}

export function ReadOnlyWorkspace({project,outputs,steps,onRefresh,error}:{project:Project;outputs:OutputDocument[];steps:WorkflowStep[];onRefresh:()=>void|Promise<void>;error:string}){
 const [view,setView]=useState<View>('directions');
 const [revision,setRevision]=useState(0);
 const brief=useReadingData<{content_markdown:string}>(`/projects/${project.id}/brief`,view==='brief',revision);
 const threads=useReadingData<ChatThread[]>(`/projects/${project.id}/chat/threads`,view==='conversations',revision);
 const sources=useReadingData<SourceMaterialOut[]>(`/projects/${project.id}/source-materials`,view==='sources',revision);
 useEffect(()=>{
  const source=new EventSource(`${process.env.NEXT_PUBLIC_API_BASE_URL||'/api'}/projects/${project.id}/outputs/events`,{withCredentials:true});
  const refresh=()=>{setRevision(value=>value+1);void onRefresh();};
  for(const event of ['connected','output_created','output_updated','output_status_changed','output_submitted','output_approved','output_rejected','client_feedback','feedback_updated'])source.addEventListener(event,refresh);
  return()=>source.close();
 },[project.id,onRefresh]);
 const selected=view==='brief'?brief:view==='conversations'?threads:sources;
 function openOutput(output:OutputDocument){setView('directions');requestAnimationFrame(()=>{const title=document.getElementById(`reader-output-${output.id}`);title?.scrollIntoView({block:'start'});title?.focus();});}
 return <main className="min-h-dvh"><TopNav/><div className="page-container max-w-[1200px]">
  <Link className="inline-flex min-h-11 items-center gap-2 text-sm text-muted hover:text-ink" href="/projects"><ArrowLeft size={16} aria-hidden="true"/>Back to projects</Link>
  <header className="my-8"><p className="label mb-4">{project.project_type} branding / {project.client_name||project.market||'Studio project'}</p><h1 className="display-title break-words text-5xl sm:text-6xl">{project.name}</h1><p className="mt-5 flex items-center gap-2 text-sm font-medium"><LockKeyhole size={16} aria-hidden="true"/>View-only access</p><p className="mt-2 max-w-2xl text-sm leading-6 text-muted">Read the brief, follow the thinking, and see the studio's saved directions. Ask a studio editor when something needs to change.</p></header>
  {error&&<p role="alert" className="mb-5 rounded-md bg-red-50 p-4 text-sm text-red-700">{error} <button className="underline" onClick={()=>void onRefresh()}>Retry project</button></p>}
  <div className="grid items-start gap-8 lg:grid-cols-[220px_minmax(0,1fr)]">
   <aside aria-label="Project progress" className="hidden rounded-lg border border-line bg-white p-5 lg:sticky lg:top-6 lg:block"><h2 className="label mb-5">The process</h2><ReadingProgress steps={steps}/></aside>
   <details className="rounded-lg border border-line bg-white p-4 lg:hidden"><summary className="min-h-11 cursor-pointer text-sm font-medium">Project progress / {steps.filter(step=>step.status==='completed').length} of {steps.length} steps complete</summary><div className="pt-4"><ReadingProgress steps={steps}/></div></details>
   <section className="min-w-0"><div className="mb-6 flex flex-wrap gap-1 border-b border-line pb-3" aria-label="Read the project">{([['directions','Saved directions'],['brief','Project brief'],['conversations','Conversations'],['feedback','Client feedback'],['sources','Source materials'],['decisions','Decisions']] as const).map(([key,label])=><button key={key} aria-pressed={view===key} className={`min-h-11 rounded-md px-3 text-sm ${view===key?'bg-ink text-paper':'text-muted hover:bg-white'}`} onClick={()=>setView(key)}>{label}</button>)}</div>
    {view==='directions'&&<div className="space-y-5">{outputs.map(output=><article key={output.id} className="rounded-lg border border-line bg-white p-5 sm:p-8"><p className="label mb-4">{output.output_type.replace(/_/g,' ')} / {statusLabels[output.status]||output.status}</p><h2 id={`reader-output-${output.id}`} tabIndex={-1} className="mb-6 scroll-mt-6 text-2xl font-medium">{output.title}</h2><MarkdownText content={output.content_markdown} className="client-prose text-base"/></article>)}{!outputs.length&&<EmptyReading title="The thinking is taking shape." text="Saved directions will appear here as the studio develops the work."/>}</div>}
    {view==='feedback'&&<ClientFeedbackPanel readOnly projectId={project.id} revision={revision} outputs={outputs} onCountChange={ignoreCount} onOpenOutput={openOutput}/>}
    {['brief','conversations','sources'].includes(view)&&<>{selected.loading&&<p role="status" className="mb-5 text-sm text-muted">Loading {view==='brief'?'the brief':view}…</p>}{selected.error&&<p role="alert" className="mb-5 rounded-md bg-red-50 p-4 text-sm text-red-700">{selected.error} <button className="min-h-11 underline" onClick={()=>setRevision(value=>value+1)}>Retry {view}</button></p>}</>}
    {view==='brief'&&brief.data&&<article className="rounded-lg border border-line bg-white p-5 sm:p-8"><h2 className="display-title mb-6 text-3xl">The project brief.</h2>{brief.data.content_markdown?<MarkdownText content={brief.data.content_markdown} className="client-prose text-base"/>:<p className="text-sm text-muted">The studio has not added a brief yet.</p>}</article>}
    {view==='conversations'&&threads.data&&<div className="space-y-3">{threads.data.map(thread=><ReadingConversation key={thread.id} projectId={project.id} thread={thread}/>)}{!threads.data.length&&<EmptyReading title="The conversation starts here." text="Studio conversations will appear as the team develops the project."/>}</div>}
    {view==='sources'&&sources.data&&<div className="space-y-3">{sources.data.map(source=><article key={source.id} className="rounded-lg border border-line bg-white p-5"><h2 className="text-lg font-medium">{source.title}</h2><p className="mt-2 text-xs text-muted">{source.mime_type||source.source_type}</p>{source.content&&<p className="mt-4 whitespace-pre-wrap break-words text-sm leading-6">{source.content}</p>}{source.file_path&&<a className="studio-button-secondary mt-4" href={`${process.env.NEXT_PUBLIC_API_BASE_URL||'/api'}/source-materials/${source.id}/download`}><Download size={16} aria-hidden="true"/>Download source</a>}</article>)}{!sources.data.length&&<EmptyReading title="References will live here." text="Source files shared by the studio will appear in this view."/>}</div>}
    {view==='decisions'&&<div className="rounded-lg border border-line bg-white p-5 sm:p-8"><DecisionLogPanel projectId={project.id} outputs={outputs} readOnly /></div>}
   </section>
  </div>
 </div></main>;
}
function EmptyReading({title,text}:{title:string;text:string}){return <div className="rounded-lg border border-dashed border-line p-7"><h2 className="display-title text-3xl">{title}</h2><p className="mt-4 text-sm leading-6 text-muted">{text}</p></div>;}
function ReadingConversation({projectId,thread}:{projectId:number;thread:ChatThread}){
 const [open,setOpen]=useState(false),[messages,setMessages]=useState<ChatMessageOut[]|null>(null),[error,setError]=useState(''),[loading,setLoading]=useState(false),[attempt,setAttempt]=useState(0);
 useEffect(()=>{if(!open||messages!==null)return;let cancelled=false;setLoading(true);setError('');api<ChatMessageOut[]>(`/projects/${projectId}/chat/messages?thread_id=${thread.id}`).then(result=>{if(!cancelled)setMessages(result);}).catch(reason=>{if(!cancelled)setError(reason.message||'Could not load this conversation.');}).finally(()=>{if(!cancelled)setLoading(false);});return()=>{cancelled=true;};},[projectId,thread.id,open,attempt]);
 return <article className="rounded-lg border border-line bg-white p-5"><button aria-expanded={open} className="min-h-11 w-full text-left" onClick={()=>setOpen(value=>!value)}><span className="block text-base font-medium">{thread.title}</span><span className="mt-1 block text-xs text-muted">{thread.workflow_step.replace(/_/g,' ')} / {thread.message_count} messages / {open?'Close reading':'Read conversation'}</span></button>{open&&<div className="mt-5 space-y-5 border-t border-line pt-5">{loading&&<p role="status" className="text-sm text-muted">Loading conversation…</p>}{error&&<p role="alert" className="text-sm text-red-700">{error} <button className="min-h-11 underline" onClick={()=>setAttempt(value=>value+1)}>Retry conversation</button></p>}{messages?.map(message=><div key={message.id}><p className="label mb-3">{message.role==='assistant'?(message.provider==='mock'?'Preview response':'Studio assistant'):'Studio team'}</p><MarkdownText content={message.content} className="client-prose text-sm"/></div>)}{messages?.length===0&&<p className="text-sm text-muted">No messages in this conversation yet.</p>}</div>}</article>;
}

function ReadingProgress({steps}:{steps:WorkflowStep[]}){return <ol className="space-y-4">{steps.map((step,index)=><li key={step.id} className="flex items-start gap-3 text-sm"><span className="text-xs text-muted">{String(index+1).padStart(2,'0')}</span><div><p className="leading-5">{step.label}</p><p className="mt-1 text-xs text-muted">{statusLabels[step.status]||step.status}</p></div></li>)}</ol>;}
