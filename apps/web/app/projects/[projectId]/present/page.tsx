"use client";
import { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, ArrowRight, Radio } from "lucide-react";
import { api, OutputDocument } from "@/lib/api";
import { presentationSocket } from "@/lib/presentation-ws";
import { ClientSharing } from "@/components/workspace/ClientSharing";
import { MarkdownText } from "@/components/workspace/MarkdownText";
export default function PresenterPage(){
  const {projectId}=useParams<{projectId:string}>();
  return <Presenter key={projectId} projectId={Number(projectId)}/>;
}
function Presenter({projectId}:{projectId:number}){
  const [slides,setSlides]=useState<OutputDocument[]|null>(null);
  const [room,setRoom]=useState('');
  const [index,setIndex]=useState(0);
  const [count,setCount]=useState(0);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const [loadingError,setLoadingError]=useState('');
  const [attempt,setAttempt]=useState(0);
  const [socketAttempt,setSocketAttempt]=useState(0);
  const [connection,setConnection]=useState<'idle'|'connecting'|'connected'|'disconnected'>('idle');
  const [pending,setPending]=useState('');
  const pendingRef=useRef(false);
  const socketRef=useRef<WebSocket|null>(null);
  useEffect(()=>{
    let cancelled=false;setLoadingError('');
    api<OutputDocument[]>(`/projects/${projectId}/outputs`).then(result=>{if(!cancelled)setSlides(result.filter(output=>['reviewed','approved','used_in_deck'].includes(output.status)).sort((a,b)=>a.id-b.id));}).catch(err=>{if(!cancelled)setLoadingError(err.message||'Could not load the presentation.');});
    return()=>{cancelled=true;};
  },[projectId,attempt]);
  useEffect(()=>{
    if(!room)return;
    let active=true;setConnection('connecting');
    const socket=presentationSocket(`/presentation/${room}/presenter`);socketRef.current=socket;
    socket.onopen=()=>{if(active)setConnection('connected');};
    socket.onmessage=event=>{
      if(!active)return;
      try{const message=JSON.parse(event.data);
        if(message.type==='presenter_status'){setIndex(message.current_slide||0);setCount(message.client_count||0);}
        if(message.type==='client_count')setCount(message.client_count||0);
        if(message.type==='reaction')setNotice(`A client ${message.reaction==='love'?'loves':message.reaction==='thumbs_up'?'likes':'has a question about'} this direction.`);
        if(message.type==='raise_hand')setNotice('A client would like to speak.');
        if(message.type==='qa_answer')setNotice(`Client question: ${message.question}\nAI answer: ${message.answer}`);
        if(message.type==='room_ended'){setRoom('');setConnection('idle');setNotice('The presentation has ended.');}
      }catch{setError('An update could not be read. Reconnect if the room stops updating.');}
    };
    socket.onclose=()=>{if(active)setConnection('disconnected');};
    socket.onerror=()=>{if(active)setError('The live connection was interrupted. Reconnect to continue.');};
    return()=>{active=false;socket.close();socketRef.current=null;};
  },[room,socketAttempt]);
  async function start(){
    if(pendingRef.current||!slides?.length)return;pendingRef.current=true;setPending('start');setError('');
    try{const result=await api<{room_id:string}>(`/projects/${projectId}/presentation/start`,{method:'POST'});setRoom(result.room_id);}
    catch(err){setError(err instanceof Error?err.message:'Could not start the presentation. Try again.');}
    finally{pendingRef.current=false;setPending('');}
  }
  async function end(){
    if(pendingRef.current)return;pendingRef.current=true;setPending('end');setError('');
    try{await api(`/presentation/${room}/end`,{method:'POST'});setRoom('');setConnection('idle');setNotice('The presentation has ended.');}
    catch(err){setError(err instanceof Error?err.message:'Could not end the presentation. Try again.');}
    finally{pendingRef.current=false;setPending('');}
  }
  function change(next:number){
    const target=Math.max(0,Math.min((slides?.length||1)-1,next));
    if(room){const socket=socketRef.current;if(socket?.readyState!==WebSocket.OPEN){setError('Reconnect before changing the shared slide.');return;}socket.send(JSON.stringify({type:'slide_change',slide_index:target}));}
    setIndex(target);
  }
  const slide=slides?.[index];
  return <main className="page-container max-w-[1200px]">
    <header className="mb-8 flex flex-wrap items-center justify-between gap-4"><Link href={`/projects/${projectId}`} className="inline-flex min-h-11 items-center gap-2 text-sm hover:underline"><ArrowLeft size={16} aria-hidden="true"/>Back to workspace</Link><div className="flex flex-wrap items-center gap-3">{room?<><ClientSharing projectId={projectId} roomId={room}/><button className="studio-button-secondary" disabled={!!pending} onClick={()=>void end()}>{pending==='end'?'Ending…':'End live session'}</button></>:<button className="studio-button" disabled={!!pending||!slides?.length} onClick={()=>void start()}><Radio size={16} aria-hidden="true"/>{pending==='start'?'Starting…':'Start live session'}</button>}</div></header>
    <div className="mb-5 flex flex-wrap items-center justify-between gap-3"><p className="label">{room?'Live presentation':'Presentation rehearsal'}</p><p role="status" className="text-sm text-muted">{room?`${connection==='connected'?'Connected':connection==='connecting'?'Connecting…':'Disconnected'} · ${count} ${count===1?'client':'clients'}`:'Only reviewed and approved work is shown to clients.'}</p></div>
    {error&&<p role="alert" className="mb-5 rounded-md bg-red-50 p-4 text-sm text-red-700">{error}</p>}{connection==='disconnected'&&room&&<button className="studio-button-secondary mb-5" onClick={()=>{setError('');setSocketAttempt(value=>value+1);}}>Reconnect presentation</button>}
    {loadingError?<div className="studio-card p-8"><h1 className="display-title text-4xl">We couldn’t prepare the presentation.</h1><p role="alert" className="mt-4 text-sm text-muted">{loadingError}</p><button className="studio-button mt-5" onClick={()=>setAttempt(value=>value+1)}>Retry presentation</button></div>:!slides?<p role="status">Loading shared directions…</p>:!slides.length?<div className="studio-card p-8 sm:p-12"><h1 className="display-title text-4xl">Choose the work to share.</h1><p className="mt-4 max-w-lg text-sm leading-6 text-muted">Mark an output as reviewed or approved in your workspace. It will then be available for client presentations.</p><Link className="studio-button mt-6" href={`/projects/${projectId}`}>Return to outputs</Link></div>:<section className="rounded-lg border border-line bg-white p-6 sm:p-12"><p className="label mb-6">Direction {index+1} of {slides.length}</p><h1 className="display-title break-words text-4xl sm:text-6xl">{slide?.title||'Shared direction unavailable'}</h1>{slide&&<MarkdownText content={slide.content_markdown} className="client-prose mt-8 max-w-3xl text-base"/>}<div className="mt-10 flex flex-wrap justify-between gap-4 border-t border-line pt-6"><button className="studio-button-secondary" disabled={index===0||!!room&&connection!=='connected'} onClick={()=>change(index-1)}><ArrowLeft size={16} aria-hidden="true"/>Previous</button><button className="studio-button" disabled={index===slides.length-1||!!room&&connection!=='connected'} onClick={()=>change(index+1)}>Next<ArrowRight size={16} aria-hidden="true"/></button></div></section>}
    {notice&&<section className="studio-card mt-6 p-6" aria-labelledby="room-feedback"><h2 id="room-feedback" className="label">From the room</h2><p role="status" className="mt-4 whitespace-pre-wrap text-sm leading-6">{notice}</p></section>}
  </main>;
}
