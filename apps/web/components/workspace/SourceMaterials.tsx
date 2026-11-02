"use client";
import { useEffect, useRef, useState } from "react";
import { api, SourceMaterialOut, uploadSourceMaterial, deleteSourceMaterial } from "@/lib/api";
import { Upload, FileText, ImageIcon, Trash2, Download } from "lucide-react";
import { formatFileSize } from "@/lib/upload";
const ACCEPT=".pdf,.txt,text/plain,image/png,image/jpeg,image/webp,image/gif";
export function SourceMaterials({projectId}:{projectId:number}) {
  const [materials,setMaterials]=useState<SourceMaterialOut[]>([]);
  const [loading,setLoading]=useState(true);
  const [loadError,setLoadError]=useState('');
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const [showList,setShowList]=useState(false);
  const [attempt,setAttempt]=useState(0);
  const [pending,setPending]=useState('');
  const pendingRef=useRef(false);
  const [deleteId,setDeleteId]=useState<number|null>(null);
  const fileInputRef=useRef<HTMLInputElement>(null);
  const API_BASE=process.env.NEXT_PUBLIC_API_BASE_URL||'/api';
  useEffect(()=>{
    let cancelled=false;setLoading(true);setLoadError('');
    api<SourceMaterialOut[]>(`/projects/${projectId}/source-materials`).then(result=>{if(!cancelled)setMaterials(result);}).catch(err=>{if(!cancelled)setLoadError(err.message||'Could not load source materials.');}).finally(()=>{if(!cancelled)setLoading(false);});
    return()=>{cancelled=true;};
  },[projectId,attempt]);
  async function upload(event:React.ChangeEvent<HTMLInputElement>){
    const files=Array.from(event.target.files||[]);if(!files.length||pendingRef.current)return;
    pendingRef.current=true;setPending('upload');setError('');setNotice('');
    const failed:string[]=[];let successes=0;
    for(const file of files){
      try{const result=await uploadSourceMaterial(projectId,file);setMaterials(previous=>[...previous.filter(item=>item.id!==result.id),result]);successes++;}
      catch(err){failed.push(`${file.name}: ${err instanceof Error?err.message:'Upload failed. Try again.'}`);}
    }
    if(successes){setShowList(true);setNotice(`${successes} ${successes===1?'source uploaded':'sources uploaded'}.`);}
    if(failed.length)setError(failed.join(' '));
    pendingRef.current=false;setPending('');if(fileInputRef.current)fileInputRef.current.value='';
  }
  async function remove(id:number){
    if(pendingRef.current)return;pendingRef.current=true;setPending(`delete:${id}`);setError('');
    try{await deleteSourceMaterial(id);setMaterials(previous=>previous.filter(item=>item.id!==id));setDeleteId(null);setNotice('Source removed from this project.');}
    catch(err){setError(err instanceof Error?err.message:'Could not remove the source. Please try again.');}
    finally{pendingRef.current=false;setPending('');}
  }
  return <section aria-label="Source materials" className="shrink-0 border-t border-line bg-paper p-3">
    <div className="flex flex-wrap items-center gap-2"><input ref={fileInputRef} type="file" accept={ACCEPT} multiple onChange={event=>void upload(event)} className="hidden" aria-label="Source files"/><button className="inline-flex min-h-11 items-center gap-2 rounded-md px-2 text-sm text-ink hover:bg-stonepanel" disabled={!!pending} onClick={()=>fileInputRef.current?.click()}><Upload size={16} aria-hidden="true"/>{pending==='upload'?'Uploading…':'Upload source'}</button>{materials.length>0&&<button className="ml-auto min-h-11 px-2 text-xs text-muted hover:text-ink" aria-expanded={showList} aria-controls="source-files-list" onClick={()=>setShowList(previous=>!previous)}>{showList?'Hide':`${materials.length} ${materials.length===1?'file':'files'}`} · {formatFileSize(materials.reduce((sum,item)=>sum+item.file_size,0))}</button>}</div>
    {loading&&<p role="status" className="mt-2 text-xs text-muted">Loading sources…</p>}{loadError&&<p role="alert" className="mt-2 text-xs text-red-700">{loadError} <button className="underline" onClick={()=>setAttempt(value=>value+1)}>Retry sources</button></p>}{error&&<p role="alert" className="mt-2 break-words text-xs leading-5 text-red-700">{error}</p>}{notice&&<p role="status" className="mt-2 text-xs text-accent">{notice}</p>}
    {showList&&materials.length>0&&<div id="source-files-list" className="mt-3 max-h-60 overflow-y-auto">{materials.map(item=><div key={item.id} className="border-t border-line py-3"><div className="flex items-center gap-2">{item.source_type==='image'?<ImageIcon size={16} className="shrink-0 text-muted" aria-hidden="true"/>:<FileText size={16} className="shrink-0 text-muted" aria-hidden="true"/>}<div className="min-w-0 flex-1"><p className="break-words text-sm font-medium">{item.title}</p><p className="mt-1 text-xs text-muted">{item.source_type} · {formatFileSize(item.file_size)}</p></div>{item.file_path&&<a href={`${API_BASE}/source-materials/${item.id}/download`} className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-stonepanel" aria-label={`Download ${item.title}`}><Download size={16}/></a>}<button className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-stonepanel hover:text-red-700" disabled={!!pending} onClick={()=>setDeleteId(item.id)} aria-label={`Remove ${item.title}`}><Trash2 size={16}/></button></div>{deleteId===item.id&&<div className="mt-3 rounded-md border border-line bg-white p-3"><p className="text-xs leading-5">Remove this source from the project? This cannot be undone.</p><div className="mt-2 flex gap-4"><button className="min-h-11 text-xs text-red-700 underline" disabled={!!pending} onClick={()=>void remove(item.id)}>{pending===`delete:${item.id}`?'Removing…':'Remove source'}</button><button className="min-h-11 text-xs underline" disabled={!!pending} onClick={()=>setDeleteId(null)}>Keep source</button></div></div>}</div>)}</div>}
  </section>;
}
