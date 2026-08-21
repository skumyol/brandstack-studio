"use client";
import { useEffect, useState } from "react";
import { presentationSocket } from "@/lib/presentation-ws";
import { ReactionBar } from "./ReactionBar";
type Slide = { title: string; content: string; narration?: string };
export function ClientLiveView({ roomId, token, slides }: { roomId: string; token: string; slides: Slide[] }) {
 const [index,setIndex]=useState(0); const [answer,setAnswer]=useState(""); const [question,setQuestion]=useState(""); const [ws,setWs]=useState<WebSocket|null>(null);
 useEffect(()=>{const socket=presentationSocket(`/presentation/${roomId}/client/${token}`); socket.onmessage=e=>{const m=JSON.parse(e.data); if(m.type==="slide_change")setIndex(m.slide_index); if(m.type==="qa_answer")setAnswer(m.answer);}; setWs(socket); return()=>socket.close();},[roomId,token]);
 const send=(m: object)=>ws?.readyState===WebSocket.OPEN&&ws.send(JSON.stringify(m)); const slide=slides[index];
 return <main className="flex min-h-screen flex-col justify-between bg-ink p-8 text-paper"><div className="mx-auto w-full max-w-5xl flex-1"><div className="mb-8 text-xs uppercase tracking-widest opacity-60">Live presentation · {index+1} / {slides.length}</div><h1 className="text-4xl font-semibold">{slide?.title || "Waiting for presenter"}</h1><div className="mt-8 whitespace-pre-wrap text-lg leading-relaxed opacity-90">{slide?.content}</div>{answer&&<div className="mt-8 max-w-xl rounded-2xl bg-white/10 p-4 text-sm"><b>AI answer</b><p className="mt-2">{answer}</p></div>}</div><div className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-4"><ReactionBar onReact={reaction=>send({type:"reaction",reaction})} onRaiseHand={()=>send({type:"raise_hand"})}/><form className="flex gap-2" onSubmit={e=>{e.preventDefault();if(question.trim())send({type:"question",question});setQuestion("")}}><input className="rounded-full bg-white/10 px-4 py-2 text-sm outline-none" value={question} onChange={e=>setQuestion(e.target.value)} placeholder="Ask a question…"/><button className="studio-button" type="submit">Ask</button></form></div></main>;
}
