"use client";
import { useEffect, useRef, useState } from "react";
import { ImagePlus } from "lucide-react";
import { api, responseError } from "@/lib/api";

export function StudioBrandingPreview({orgId,name,logoUrl,primary,secondary,welcome,disabled,onLogoSaved,onBusyChange}:{
  orgId:number;name:string;logoUrl:string;primary:string;secondary:string;welcome:string;disabled:boolean;
  onLogoSaved:(id:number,url:string)=>void;onBusyChange:(id:number,busy:boolean)=>void;
}){
  const [file,setFile]=useState<File|null>(null);
  const [preview,setPreview]=useState("");
  const [pending,setPending]=useState(false);
  const pendingRef=useRef(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [confirmRemove,setConfirmRemove]=useState(false);
  const [imageFailed,setImageFailed]=useState(false);
  const mounted=useRef(false);
  const input=useRef<HTMLInputElement>(null);
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  useEffect(()=>{
    if(!file){setPreview("");return;}
    const url=URL.createObjectURL(file);setPreview(url);return()=>URL.revokeObjectURL(url);
  },[file]);
  function selectFile(event:React.ChangeEvent<HTMLInputElement>){
    const selected=event.target.files?.[0];if(!selected)return;
    setError("");setNotice("");
    if(!['image/svg+xml','image/png','image/jpeg','image/webp','image/gif'].includes(selected.type)){setError('Choose an SVG, PNG, JPEG, WebP, or GIF logo.');event.target.value='';return;}
    if(selected.size>2*1024*1024){setError('Choose a logo that is 2 MB or smaller.');event.target.value='';return;}
    setFile(selected);setConfirmRemove(false);
  }
  async function saveLogo(remove=false){
    if(pendingRef.current||disabled||!remove&&!file)return;
    pendingRef.current=true;setPending(true);setError("");setNotice("");onBusyChange(orgId,true);
    try{
      let result:{logo_url:string};
      if(remove)result=await api(`/organizations/${orgId}/logo`,{method:'DELETE'});
      else{
        const body=new FormData();body.append('logo',file!);
        const response=await fetch(`${process.env.NEXT_PUBLIC_API_BASE_URL||'/api'}/organizations/${orgId}/logo`,{method:'POST',credentials:'include',body});
        if(!response.ok)throw await responseError(response);
        result=await response.json();
      }
      // Only the logo belongs to this request; keep independent color/text drafts.
      onLogoSaved(orgId,result.logo_url);
      if(mounted.current){setFile(null);setConfirmRemove(false);setNotice(remove?'Studio logo removed.':'Studio logo saved.');if(input.current)input.current.value='';}
    }catch(err){if(mounted.current)setError(err instanceof Error?err.message:'Could not save the logo. Your selection is kept; try again.');}
    finally{pendingRef.current=false;onBusyChange(orgId,false);if(mounted.current)setPending(false);}
  }
  const image=preview||(logoUrl?`${process.env.NEXT_PUBLIC_API_BASE_URL||'/api'}${logoUrl}`:'');
  useEffect(()=>{setImageFailed(false);},[image]);
  return <section aria-label="Studio branding preview" className="space-y-4 rounded-lg border border-line p-4 sm:p-5">
    <div className="flex flex-wrap items-center justify-between gap-3"><h3 className="text-sm font-medium">Preview the client experience</h3><span className="label">Preview</span></div>
    <div className="overflow-hidden rounded-md border border-line" style={{backgroundColor:secondary,color:primary}}>
      <div className="flex min-h-20 items-center border-b border-current/15 px-5 py-4">{image&&!imageFailed?<img onError={()=>setImageFailed(true)} src={image} alt={`${name} studio logo preview`} className="max-h-12 max-w-[220px] object-contain"/>:<span className="text-sm font-medium">{name}</span>}</div>
      <div className="p-5 sm:p-7"><p className="text-xs uppercase tracking-[.14em]">Your client's project / Shared review</p><h4 className="display-title mt-5 break-words text-3xl sm:text-4xl">A thoughtful direction.</h4><p className="mt-4 whitespace-pre-wrap break-words text-sm leading-6">{welcome||'Your welcome message will appear here.'}</p></div>
    </div>
    {imageFailed&&<p role="status" className="text-sm text-muted">This logo could not be displayed. Choose a readable image to replace it.</p>}
    <div><label htmlFor={`studio-logo-${orgId}`} className="label">Studio logo</label><input ref={input} id={`studio-logo-${orgId}`} className="input mt-2 w-full text-xs file:mr-3 file:rounded-md file:border-0 file:bg-stonepanel file:px-3 file:py-2 file:text-ink" type="file" accept="image/svg+xml,image/png,image/jpeg,image/webp,image/gif" onChange={selectFile} disabled={disabled||pending}/><p className="mt-2 text-xs leading-5 text-muted">SVG, PNG, JPEG, WebP, or GIF, up to 2 MB. A transparent logo works well. Logo changes apply when you upload; colors and welcome text use Save branding.</p></div>
    {file&&<div className="flex flex-wrap items-center gap-3"><button className="studio-button text-xs" disabled={disabled||pending} onClick={()=>void saveLogo()}><ImagePlus size={16} aria-hidden="true"/>{pending?'Uploading…':'Upload logo'}</button><button className="min-h-11 text-xs text-muted underline" disabled={pending} onClick={()=>{setFile(null);setError('');if(input.current)input.current.value='';}}>Discard selection</button></div>}
    {!file&&logoUrl&&<button className="min-h-11 text-xs text-red-700 underline" disabled={disabled||pending} onClick={()=>setConfirmRemove(true)}>Remove studio logo</button>}
    {confirmRemove&&<div className="rounded-md bg-paper p-3"><p className="text-sm">Remove the logo from your client portal?</p><div className="mt-3 flex gap-4"><button className="min-h-11 text-xs text-red-700 underline" disabled={disabled||pending} onClick={()=>void saveLogo(true)}>{pending?'Removing…':'Remove logo'}</button><button className="min-h-11 text-xs underline" disabled={pending} onClick={()=>setConfirmRemove(false)}>Keep logo</button></div></div>}
    {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}{notice&&<p role="status" className="text-sm text-accent">{notice}</p>}
  </section>;
}
