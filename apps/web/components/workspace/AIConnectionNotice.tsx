"use client";
import { useCallback, useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { api } from "@/lib/api";

export function useAIConnection() {
  const [state,setState]=useState<'loading'|'configured'|'preview'|'error'>('loading');
  const [attempt,setAttempt]=useState(0);
  const retry=useCallback(()=>setAttempt(value=>value+1),[]);
  useEffect(()=>{
    let cancelled=false;
    api<{provider:string}[]>('/provider-keys').then(keys=>{if(!cancelled)setState(keys.some(key=>key.provider!=='mock')?'configured':'preview');}).catch(()=>{if(!cancelled)setState('error');});
    return()=>{cancelled=true;};
  },[attempt]);
  useEffect(()=>{window.addEventListener('focus',retry);return()=>window.removeEventListener('focus',retry);},[retry]);
  return {state,retry};
}

export function AIConnectionNotice({state,onRetry}:{state:'loading'|'configured'|'preview'|'error';onRetry:()=>void}) {
  if(state==='configured')return null;
  return <div className="shrink-0 border-b border-line bg-paper px-4 py-3 text-xs leading-5 text-muted" aria-label="AI connection">
    {state==='loading'?'Checking your AI connection…':state==='preview'?<><span className="font-medium text-ink">Preview mode.</span> Auto uses sample responses until you connect an AI provider. </>:<>Could not check your AI connection. <button className="min-h-9 underline" onClick={onRetry}>Retry connection check</button> </>}
    {state!=='loading'&&<a className="inline-flex min-h-9 items-center gap-1 font-medium text-accent underline underline-offset-2" href="/settings#provider-keys-title" target="_blank" rel="noopener noreferrer">Connect a provider<ExternalLink size={12} aria-hidden="true"/><span className="sr-only"> (opens in a new tab)</span></a>}
  </div>;
}
