"use client";
import { useEffect, useRef, useState } from "react";
import { api, OrgMember } from "@/lib/api";

const roles:Record<string,string>={owner:'Owner',admin:'Admin',member:'Member',viewer:'Viewer'};
export function OrganizationTeam({orgId,name}:{orgId:number;name:string}){
 const [members,setMembers]=useState<OrgMember[]>([]),[userId,setUserId]=useState<number|null>(null);
 const [loading,setLoading]=useState(true),[loadError,setLoadError]=useState(''),[attempt,setAttempt]=useState(0);
 const [email,setEmail]=useState(''),[role,setRole]=useState('member'),[drafts,setDrafts]=useState<Record<number,string>>({});
 const [pending,setPending]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const [remove,setRemove]=useState<OrgMember|null>(null),[selfChange,setSelfChange]=useState<{member:OrgMember;role:string}|null>(null);
 const pendingRef=useRef(false),mounted=useRef(false);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 useEffect(()=>{
  let cancelled=false;setLoading(true);setLoadError('');
  Promise.all([api<OrgMember[]>(`/organizations/${orgId}/members`),api<{id:number}>('/auth/me')]).then(([people,user])=>{if(!cancelled){setMembers(people);setUserId(user.id);}}).catch(reason=>{if(!cancelled)setLoadError(reason.message||'Could not load the studio team.');}).finally(()=>{if(!cancelled)setLoading(false);});
  return()=>{cancelled=true;};
 },[orgId,attempt]);
 const currentRole=members.find(member=>member.user_id===userId)?.role;
 const canManage=currentRole==='owner'||currentRole==='admin';
 const owners=members.filter(member=>member.role==='owner').length;
 async function run(key:string,operation:()=>Promise<void>){
  if(pendingRef.current)return;pendingRef.current=true;setPending(key);setError('');setNotice('');
  try{await operation();}catch(reason){if(mounted.current)setError(reason instanceof Error?reason.message:'Could not update studio access. Try again.');}
  finally{pendingRef.current=false;if(mounted.current)setPending('');}
 }
 async function add(event:React.FormEvent){
  event.preventDefault();if(!email.trim())return;
  await run('add',async()=>{const member=await api<OrgMember>(`/organizations/${orgId}/members`,{method:'POST',body:JSON.stringify({email:email.trim(),role})});if(mounted.current){setMembers(previous=>[...previous,member]);setEmail('');setNotice(`${member.name||member.email} now has ${roles[member.role]?.toLowerCase()||member.role} access.`);}});
 }
 async function changeRole(member:OrgMember,next:string){
  await run(`role:${member.user_id}`,async()=>{const updated=await api<OrgMember>(`/organizations/${orgId}/members/${member.user_id}`,{method:'PATCH',body:JSON.stringify({role:next})});if(mounted.current){setMembers(previous=>previous.map(row=>row.user_id===member.user_id?updated:row));setDrafts(previous=>{const copy={...previous};delete copy[member.user_id];return copy;});setSelfChange(null);setNotice(`Access updated for ${updated.name||updated.email}.`);}});
 }
 async function removeMember(member:OrgMember){
  await run(`remove:${member.user_id}`,async()=>{await api(`/organizations/${orgId}/members/${member.user_id}`,{method:'DELETE'});if(mounted.current){setMembers(previous=>previous.filter(row=>row.user_id!==member.user_id));setRemove(null);setNotice(`${member.name||member.email} was removed from the studio.`);}});
 }
 return <section aria-label="Studio team" className="studio-card mt-8 p-6 sm:p-8">
  <div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-xl font-medium">People at {name}</h2><p className="mt-2 text-sm leading-6 text-muted">Members can edit studio projects. Viewers can read the work. Owners and admins manage team access.</p></div><button className="min-h-11 text-xs text-accent underline" disabled={loading||!!pending} onClick={()=>setAttempt(value=>value+1)}>Refresh team</button></div>
  {loading&&<p role="status" className="mt-4 text-sm text-muted">Loading studio members…</p>}
  {loadError&&<p role="alert" className="mt-4 text-sm text-red-700">{loadError} <button className="min-h-11 underline" onClick={()=>setAttempt(value=>value+1)}>Retry team</button></p>}
  {error&&<p role="alert" className="mt-4 rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}{notice&&<p role="status" className="mt-4 rounded-md bg-paper p-3 text-sm text-accent">{notice}</p>}
  <div className="mt-5 divide-y divide-line">{members.map(member=>{
   const lastOwner=member.role==='owner'&&owners===1;
   const draft=drafts[member.user_id]||member.role;
   const canRemove=canManage&&!lastOwner&&member.user_id!==userId&&(currentRole==='owner'||member.role!=='owner');
   return <article key={member.user_id} aria-label={`Team member ${member.email}`} className="py-4">
    <div className="flex flex-wrap items-center justify-between gap-3"><div className="min-w-0"><h3 className="break-words text-sm font-medium">{member.name||member.email}{member.user_id===userId?' (you)':''}</h3><p className="mt-1 break-all text-xs text-muted">{member.email}</p></div><div className="flex flex-wrap items-center gap-3">
     {currentRole==='owner'?<><select aria-label={`Role for ${member.email}`} className="input w-auto text-xs" disabled={!!pending||lastOwner} value={draft} onChange={event=>setDrafts(previous=>({...previous,[member.user_id]:event.target.value}))}>{Object.entries(roles).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select>{draft!==member.role&&<button className="studio-button-secondary text-xs" disabled={!!pending} onClick={()=>member.user_id===userId?setSelfChange({member,role:draft}):void changeRole(member,draft)}>Update role</button>}</>:<span className="rounded-full bg-paper px-3 py-1 text-xs text-muted">{roles[member.role]||member.role}</span>}
     {canRemove&&<button className="min-h-11 text-xs text-red-700 underline" disabled={!!pending} onClick={()=>setRemove(member)}>Remove</button>}
    </div></div>
    {lastOwner&&<p className="mt-3 text-xs text-muted">At least one owner must remain. Add another owner before changing this access.</p>}
    {remove?.user_id===member.user_id&&<div className="mt-4 rounded-md bg-paper p-4"><p className="text-sm">Remove {member.name||member.email} from this studio? They will lose organization access.</p><div className="mt-3 flex gap-4"><button className="min-h-11 text-xs text-red-700 underline" disabled={!!pending} onClick={()=>void removeMember(member)}>{pending===`remove:${member.user_id}`?'Removing…':'Remove member'}</button><button className="min-h-11 text-xs underline" disabled={!!pending} onClick={()=>setRemove(null)}>Keep member</button></div></div>}
    {selfChange?.member.user_id===member.user_id&&<div className="mt-4 rounded-md bg-paper p-4"><p className="text-sm">Change your own role to {roles[selfChange.role]?.toLowerCase()}? Another owner may need to restore your access.</p><div className="mt-3 flex gap-4"><button className="min-h-11 text-xs underline" disabled={!!pending} onClick={()=>void changeRole(member,selfChange.role)}>Confirm my role change</button><button className="min-h-11 text-xs underline" disabled={!!pending} onClick={()=>setSelfChange(null)}>Keep my access</button></div></div>}
   </article>;
  })}</div>
  {!loading&&!loadError&&canManage&&<form className="mt-5 border-t border-line pt-5" onSubmit={add}><h3 className="mb-2 text-sm font-medium">Add a teammate</h3><p className="mb-4 text-xs leading-5 text-muted">They need a BrandStack account first. Adding access does not send an email.</p><fieldset disabled={!!pending} className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_180px]"><div><label htmlFor={`team-email-${orgId}`} className="label">Teammate email</label><input id={`team-email-${orgId}`} type="email" autoComplete="email" required className="input mt-2" value={email} onChange={event=>setEmail(event.target.value)} placeholder="colleague@studio.com"/></div><div><label htmlFor={`team-role-${orgId}`} className="label">Access level</label><select id={`team-role-${orgId}`} className="input mt-2" value={role} onChange={event=>setRole(event.target.value)}><option value="member">Member · Can edit</option><option value="viewer">Viewer · Read only</option><option value="admin">Admin · Team & branding</option>{currentRole==='owner'&&<option value="owner">Owner · Full control</option>}</select></div></fieldset><button className="studio-button mt-4" disabled={!!pending}>{pending==='add'?'Adding…':'Add teammate'}</button></form>}
  {!loading&&!loadError&&!canManage&&<p className="mt-4 text-xs leading-5 text-muted">Studio owners and admins can add or remove people. Only owners can change roles.</p>}
 </section>;
}
