"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ClientLiveView } from "@/components/presentation/ClientLiveView";
import { ClientPortalLayout } from "@/components/client/ClientPortalLayout";
import { useClientPresentation } from "@/lib/client-presentation";
export default function LivePage(){
  const {token}=useParams<{token:string}>();
  const [room,setRoom]=useState<string|null>(null);
  const {data,error,retry}=useClientPresentation(token);
  useEffect(()=>{setRoom(new URLSearchParams(window.location.search).get('room')||'');},[token]);
  return <ClientPortalLayout branding={data?.view.branding}>{room&&data&&!error?<ClientLiveView key={`${room}:${token}`} roomId={room} token={token} slides={data.slides}/>:<main className="page-container max-w-2xl py-20"><Link className="inline-flex min-h-11 items-center text-sm underline" href={`/client/${token}`}>Back to review</Link>{error?<><h1 className="display-title mt-8 text-4xl">We couldn’t open the presentation.</h1><p role="alert" className="mt-4 text-sm">{error}</p><button className="studio-button mt-6" onClick={retry}>Retry presentation</button></>:room===''?<><h1 className="display-title mt-8 text-4xl">Join with your live review link.</h1><p className="mt-4 text-sm leading-6">Ask your studio for the live presentation link. You can still read the shared directions in your project review.</p></>:<p role="status" className="mt-8">Preparing the live presentation…</p>}</main>}</ClientPortalLayout>;
}
