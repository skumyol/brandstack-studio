"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { ClientLiveView } from "@/components/presentation/ClientLiveView";
type Slide={title:string;content:string;narration:string};
export default function LivePage(){const params=useParams<{token:string}>();const [room,setRoom]=useState("");const [slides,setSlides]=useState<Slide[]>([]);const [error,setError]=useState("");useEffect(()=>{const q=new URLSearchParams(window.location.search);setRoom(q.get("room")||"");api<Slide[]>(`/client/${params.token}/presentation`).then(setSlides).catch(e=>setError(e.message))},[params.token]);if(error)return <p className="p-8 text-red-600">{error}</p>;return room?<ClientLiveView roomId={room} token={params.token} slides={slides}/>:<p className="p-8">Open a live presentation link to join.</p>}
