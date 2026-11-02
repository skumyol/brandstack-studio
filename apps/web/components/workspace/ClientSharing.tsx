"use client";
import { useEffect, useRef, useState } from "react";
import { Copy, ExternalLink, Share2, X } from "lucide-react";
import { api, ClientAccessOut, OutputDocument } from "@/lib/api";

export function ClientSharing({ projectId, roomId }: { projectId: number; roomId?: string }) {
  const [open,setOpen]=useState(false);
  const trigger=useRef<HTMLButtonElement>(null);
  return <><button ref={trigger} aria-label={roomId?"Invite clients":"Share review"} className="studio-button-secondary px-3" onClick={()=>setOpen(true)}><Share2 size={16} aria-hidden="true" />{roomId?'Invite clients':<>Share<span className="hidden sm:inline">review</span></>}</button>{open&&<SharingDialog returnFocusTo={trigger.current} projectId={projectId} roomId={roomId} onClose={()=>setOpen(false)}/>}</>;
}
function SharingDialog({projectId,roomId,onClose,returnFocusTo}:{projectId:number;roomId?:string;onClose:()=>void;returnFocusTo:HTMLButtonElement|null}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const [links,setLinks]=useState<ClientAccessOut[]>([]);
  const [sharedOutputs,setSharedOutputs]=useState<OutputDocument[]|null>(null);
  const [sharedError,setSharedError]=useState("");
  const [loading,setLoading]=useState(true);
  const [loadError,setLoadError]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [attempt,setAttempt]=useState(0);
  const [email,setEmail]=useState("");
  const [role,setRole]=useState('commenter');
  const [expiry,setExpiry]=useState('30');
  const [pending,setPending]=useState('');
  const pendingRef=useRef(false);
  const [revokeId,setRevokeId]=useState<number|null>(null);
  const [origin,setOrigin]=useState('');
  useEffect(()=>{
    const previous=document.activeElement as HTMLElement|null;
    const scroll=document.body.style.overflow;
    document.body.style.overflow='hidden';setOrigin(window.location.origin);dialog.current?.showModal();
    return()=>{document.body.style.overflow=scroll;(returnFocusTo||previous)?.focus();};
  },[]);
  useEffect(()=>{
    let cancelled=false;setLoading(true);setLoadError('');
    api<ClientAccessOut[]>(`/projects/${projectId}/client-access`).then(result=>{if(!cancelled)setLinks(result);}).catch(err=>{if(!cancelled)setLoadError(err.message||'Could not load review links.');}).finally(()=>{if(!cancelled)setLoading(false);});
    return()=>{cancelled=true;};
  },[projectId,attempt]);
  useEffect(()=>{
    let cancelled=false;setSharedError("");
    api<OutputDocument[]>(`/projects/${projectId}/outputs`).then(result=>{if(!cancelled)setSharedOutputs(result.filter(output=>["reviewed","approved","used_in_deck"].includes(output.status)));}).catch(err=>{if(!cancelled)setSharedError(err.message||"Could not check the shared work.");});
    return()=>{cancelled=true;};
  },[projectId,attempt]);
  function url(link:ClientAccessOut){return `${origin}/client/${link.token}${roomId?`/live?room=${encodeURIComponent(roomId)}`:''}`;}
  async function create(event:React.FormEvent){
    event.preventDefault();if(pendingRef.current)return;
    pendingRef.current=true;setPending('create');setError('');setNotice('');
    try{const result=await api<ClientAccessOut>(`/projects/${projectId}/client-access`,{method:'POST',body:JSON.stringify({email:email.trim(),role,expires_days:expiry?Number(expiry):null})});setLinks(previous=>[result,...previous]);setEmail('');setNotice('Review link created. Copy it below and share it with your client.');}
    catch(err){setError(err instanceof Error?err.message:'Could not create the link. Try again.');}
    finally{pendingRef.current=false;setPending('');}
  }
  async function revoke(id:number){
    if(pendingRef.current)return;pendingRef.current=true;setPending(`revoke:${id}`);setError('');
    try{await api(`/projects/${projectId}/client-access/${id}`,{method:'DELETE'});setLinks(previous=>previous.filter(link=>link.id!==id));setRevokeId(null);setNotice('Review link revoked. It can no longer open the project.');}
    catch(err){setError(err instanceof Error?err.message:'Could not revoke the link. Try again.');}
    finally{pendingRef.current=false;setPending('');}
  }
  async function copy(link:ClientAccessOut){try{await navigator.clipboard.writeText(url(link));setNotice('Link copied. It is ready to share.');}catch{setError('Clipboard access is unavailable. Select and copy the link below.');}}
  return <dialog ref={dialog} aria-labelledby="sharing-title" onCancel={event=>{event.preventDefault();if(!pendingRef.current)onClose();}} className="m-auto max-h-[calc(100dvh-32px)] w-[calc(100%-32px)] max-w-2xl overflow-y-auto rounded-lg border border-line bg-white p-6 text-ink shadow-xl backdrop:bg-ink/50 sm:p-8">
    <div className="flex items-start justify-between gap-4"><div><p className="label mb-3">Client access</p><h2 id="sharing-title" className="display-title text-4xl">{roomId?'Bring clients into the room.':'Share the considered work.'}</h2></div><button className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md hover:bg-paper" disabled={!!pending} aria-label="Close sharing" onClick={onClose}><X size={18}/></button></div>
    <p className="mt-4 text-sm leading-6 text-muted">Clients see outputs marked reviewed, approved, or in the deck. Anyone with a link can use its access, so share it with the intended recipients.</p>
    <section aria-label="Work visible to clients" className="mt-5 rounded-md border border-line bg-paper p-4"><h3 className="text-sm font-medium">{sharedError ? "Shared work unavailable" : sharedOutputs ? `${sharedOutputs.length} ${sharedOutputs.length===1?'output is':'outputs are'} visible to clients` : 'Checking shared work…'}</h3>{sharedError&&<p role="alert" className="mt-2 text-sm text-red-700">{sharedError} <button className="min-h-11 underline" onClick={()=>setAttempt(value=>value+1)}>Retry shared work</button></p>}{sharedOutputs&&sharedOutputs.length>0&&<ul className="mt-3 max-h-36 space-y-2 overflow-y-auto text-sm text-muted">{sharedOutputs.map(output=><li key={output.id} className="break-words">{output.title}</li>)}</ul>}{sharedOutputs?.length===0&&<p className="mt-2 text-sm leading-6 text-muted">The client will see an empty review. Submit a saved output when you are ready to share a direction.</p>}</section>
    <form onSubmit={create} className="mt-6 border-y border-line py-6" aria-busy={pending==='create'}><fieldset disabled={!!pending} className="grid gap-4 sm:grid-cols-2"><div className="sm:col-span-2"><label className="label" htmlFor="review-email">Recipient email (optional)</label><input id="review-email" className="input mt-2" type="email" value={email} onChange={event=>setEmail(event.target.value)} placeholder="client@company.com"/><p className="mt-2 text-xs text-muted">For your records. Creating a link does not send an email.</p></div><div><label className="label" htmlFor="review-permission">Client permissions</label><select id="review-permission" className="input mt-2" value={role} onChange={event=>setRole(event.target.value)}><option value="commenter">Review, comment & approve</option><option value="viewer">View only</option></select></div><div><label className="label" htmlFor="review-expiry">Link expires</label><select id="review-expiry" className="input mt-2" value={expiry} onChange={event=>setExpiry(event.target.value)}><option value="7">In 7 days</option><option value="30">In 30 days</option><option value="90">In 90 days</option><option value="">No expiry</option></select></div></fieldset><button className="studio-button mt-5" disabled={!!pending}>{pending==='create'?'Creating link…':'Create review link'}</button></form>
    {error&&<p role="alert" className="mt-4 rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}{notice&&<p role="status" className="mt-4 text-sm text-accent">{notice}</p>}
    <h3 className="mt-6 text-sm font-medium">Shared links</h3>{loading&&<p role="status" className="mt-3 text-sm text-muted">Loading review links…</p>}{loadError&&<p role="alert" className="mt-3 text-sm text-red-700">{loadError} <button className="underline" onClick={()=>setAttempt(value=>value+1)}>Retry links</button></p>}{!loading&&!loadError&&!links.length&&<p className="mt-3 text-sm text-muted">No review links yet. Create the first one above.</p>}
    <div className="mt-4 space-y-4">{links.map(link=>{
      const expired=!!link.expires_at&&new Date(link.expires_at.endsWith('Z')||/[+-]\d\d:\d\d$/.test(link.expires_at)?link.expires_at:`${link.expires_at}Z`).getTime()<Date.now();
      return <article key={link.id} className="rounded-md border border-line p-4"><div className="flex flex-wrap items-center justify-between gap-2"><p className="break-all text-sm font-medium">{link.email||'Client review link'}</p><span className="text-xs text-muted">{expired?'Expired':link.role==='commenter'?'Can review':'View only'}</span></div><p className="mt-2 text-xs text-muted">{link.expires_at?`Expires ${new Date(link.expires_at).toLocaleDateString()}`:'No expiry'}</p><input className="input mt-3 text-xs" aria-label={`Review link for ${link.email||'client'}`} readOnly value={url(link)} onFocus={event=>event.target.select()}/><div className="mt-3 flex flex-wrap gap-3"><button disabled={expired} className="studio-button-secondary" onClick={()=>void copy(link)}><Copy size={14} aria-hidden="true"/>Copy link</button>{!expired&&<a className="studio-button-secondary" href={url(link)} target="_blank" rel="noopener noreferrer">Open<ExternalLink size={14} aria-hidden="true"/></a>}<button disabled={!!pending} className="min-h-11 px-2 text-sm text-red-700 hover:underline" onClick={()=>setRevokeId(link.id)}>Revoke</button></div>{revokeId===link.id&&<div className="mt-4 border-t border-line pt-4"><p className="text-sm">Revoke this link? The client will lose access immediately.</p><div className="mt-3 flex gap-4"><button disabled={!!pending} className="min-h-11 text-sm text-red-700 underline" onClick={()=>void revoke(link.id)}>{pending===`revoke:${link.id}`?'Revoking…':'Revoke link'}</button><button disabled={!!pending} className="min-h-11 text-sm underline" onClick={()=>setRevokeId(null)}>Keep access</button></div></div>}</article>;
    })}</div>
  </dialog>;
}
