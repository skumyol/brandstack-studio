"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { presentationSocket } from "@/lib/presentation-ws";
import { MarkdownText } from "@/components/workspace/MarkdownText";
import { ReactionBar } from "./ReactionBar";
import type { ClientSlide } from "@/components/client/Slideshow";
export function ClientLiveView({ roomId, token, slides }: { roomId: string; token: string; slides: ClientSlide[] }) {
  const [index,setIndex]=useState(0);
  const [answer,setAnswer]=useState<{question:string;answer:string} | null>(null);
  const [question,setQuestion]=useState("");
  const [pending,setPending]=useState(false);
  const pendingRef=useRef(false);
  const pendingQuestion=useRef("");
  const [connection,setConnection]=useState<'connecting'|'connected'|'disconnected'|'ended'|'revoked'>('connecting');
  const [notice,setNotice]=useState("");
  const [error,setError]=useState("");
  const [attempt,setAttempt]=useState(0);
  const [revisionText,setRevisionText]=useState("");
  const [revisionSentAt,setRevisionSentAt]=useState(0);
  const [overrides,setOverrides]=useState<Record<number,string>>({});
  const socketRef=useRef<WebSocket|null>(null);
  useEffect(()=>{
    let active=true;
    setConnection('connecting');setError("");
    const socket=presentationSocket(`/presentation/${encodeURIComponent(roomId)}/client/${encodeURIComponent(token)}`);
    socketRef.current=socket;
    socket.onopen=()=>{if(active)setConnection('connected');};
    socket.onmessage=event=>{
      if(!active)return;
      try {
        const message=JSON.parse(event.data);
        if(message.type==='presenter_status'||message.type==='slide_change') setIndex(Math.max(0,Number(message.current_slide ?? message.slide_index)||0));
        if(message.type==='qa_answer') {setAnswer({question:message.question,answer:message.answer});if(message.question===pendingQuestion.current){pendingRef.current=false;setPending(false);}}
        if(message.type==='qa_error') {setError(message.message||'Could not answer the question. Try again.');pendingRef.current=false;setPending(false);}
        if(message.type==='access_revoked'){setConnection('revoked');setError('Your review access has been withdrawn. Ask the studio for a new link.');pendingRef.current=false;setPending(false);}
        if(message.type==='room_ended') {setConnection('ended');pendingRef.current=false;setPending(false);}
        if(message.type==='revision_ready') setNotice('The presenter is reviewing an AI revision.');
        if(message.type==='revision_applied') {setOverrides(previous=>({...previous,[message.output_id]:message.content}));setNotice('The presenter updated a shared direction.');}
      } catch { setError('An update could not be read. Reconnect if the presentation stops updating.'); }
    };
    socket.onclose=()=>{if(active){setConnection(previous=>previous==='ended'||previous==='revoked'?previous:'disconnected');setPending(false);pendingRef.current=false;}};
    socket.onerror=()=>{if(active)setError('The live connection was interrupted. You can reconnect below.');};
    return()=>{active=false;socket.close();socketRef.current=null;};
  },[roomId,token,attempt]);
  function send(message:object) {
    const socket=socketRef.current;
    if(socket?.readyState!==WebSocket.OPEN) {setError('You are not connected. Reconnect before sending.');return false;}
    socket.send(JSON.stringify(message));return true;
  }
  function ask(event:React.FormEvent) {
    event.preventDefault();if(!question.trim()||pendingRef.current)return;
    setError("");
    if(send({type:'question',question:question.trim()})){pendingQuestion.current=question.trim();pendingRef.current=true;setPending(true);}
  }
  function suggestChange(event:React.FormEvent) {
    event.preventDefault();
    const outputId=slide?.output_document_id;
    if(!revisionText.trim()||!outputId||pendingRef.current||Date.now()-revisionSentAt<10000)return;
    setError("");
    if(send({type:'revision_request',output_id:outputId,instruction:revisionText.trim()})){setRevisionSentAt(Date.now());setNotice('Your suggestion was sent to the presenter.');setRevisionText('');}
  }
  const slide=slides[index];
  return <main className="page-container max-w-[1160px]">
    <div className="mb-8 flex flex-wrap items-center justify-between gap-3"><Link href={`/client/${token}`} className="inline-flex min-h-11 items-center gap-2 text-sm hover:underline"><ArrowLeft size={16} aria-hidden="true" />Back to review</Link><p role="status" className="text-xs uppercase tracking-[.12em]">{connection==='connected'?'Live · Following the presenter':connection==='connecting'?'Connecting to the presenter…':connection==='ended'?'This presentation has ended':connection==='revoked'?'Review access withdrawn':'Connection lost'}</p></div>
    {connection==='disconnected'&&<div className="mb-6 rounded-md border border-line bg-white p-4 text-sm text-ink">The live link may have closed or your connection may have dropped. <button className="ml-2 underline" onClick={()=>setAttempt(value=>value+1)}>Reconnect</button></div>}
    <section aria-label="Live presentation" className="rounded-lg border border-line bg-white p-6 text-ink sm:p-12"><p className="label mb-6">{slide?`${index+1} of ${slides.length}`:'Shared directions'}</p><h1 className="display-title break-words text-4xl sm:text-6xl">{slide?.title||(connection==='ended'?'Thank you for your time.':'Waiting for a shared direction.')}</h1>{slide&&<MarkdownText className="client-prose mt-8 max-w-3xl text-base" content={(slide.output_document_id!=null&&overrides[slide.output_document_id])||slide.content} />}</section>
    <div className="mt-6 grid items-start gap-6 lg:grid-cols-3">
      <div className="rounded-lg border border-line bg-white p-5 text-ink"><h2 className="mb-4 text-sm font-medium">Share a quick reaction</h2><ReactionBar disabled={connection!=='connected'} onReact={reaction=>{if(send({type:'reaction',reaction}))setNotice('Reaction sent to the presenter.');}} onRaiseHand={()=>{if(send({type:'raise_hand'}))setNotice('The presenter knows you would like to speak.');}} />{notice&&<p role="status" className="mt-4 text-sm text-accent">{notice}</p>}</div>
      <div className="rounded-lg border border-line bg-white p-5 text-ink"><form onSubmit={ask}><label htmlFor="live-question" className="text-sm font-medium">Ask about the direction</label><p className="mt-2 text-xs leading-5 text-muted">An AI answer will be shared with the room.</p><textarea id="live-question" maxLength={1000} rows={2} className="input mt-4" value={question} onChange={event=>setQuestion(event.target.value)} disabled={pending||connection!=='connected'} placeholder="What would you like to understand?" /><button className="studio-button mt-3" disabled={pending||connection!=='connected'||!question.trim()}>{pending?'Waiting for an answer…':'Ask question'}</button></form>{error&&<p role="alert" className="mt-4 text-sm text-red-700">{error}</p>}</div>
      <div className="rounded-lg border border-line bg-white p-5 text-ink"><form onSubmit={suggestChange}><label htmlFor="live-revision" className="text-sm font-medium">Suggest a change</label><p className="mt-2 text-xs leading-5 text-muted">Your note goes to the presenter, who can apply an AI revision live.</p><textarea id="live-revision" maxLength={1000} rows={2} className="input mt-4" value={revisionText} onChange={event=>setRevisionText(event.target.value)} disabled={connection!=='connected'||!slide?.output_document_id} placeholder="What should change in this direction?" /><button className="studio-button-secondary mt-3" disabled={connection!=='connected'||!revisionText.trim()||!slide?.output_document_id||Date.now()-revisionSentAt<10000}>Send suggestion</button></form></div>
    </div>
    {answer&&<section aria-labelledby="qa-heading" className="mt-6 rounded-lg border border-line bg-white p-6 text-ink"><h2 id="qa-heading" className="label">AI answer shared with the room</h2><p className="mt-4 font-medium">{answer.question}</p><MarkdownText className="client-prose mt-3 text-sm" content={answer.answer} /></section>}
  </main>;
}
