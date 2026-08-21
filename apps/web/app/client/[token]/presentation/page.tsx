"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { Slideshow } from "@/components/client/Slideshow";
type Slide={id:number;title:string;content:string;narration:string};
export default function PresentationPage(){const params=useParams<{token:string}>();const [slides,setSlides]=useState<Slide[]>([]);const [error,setError]=useState("");useEffect(()=>{api<Slide[]>(`/client/${params.token}/presentation`).then(setSlides).catch(e=>setError(e.message))},[params.token]);return <main className="min-h-screen p-6"><div className="mx-auto max-w-6xl">{error?<p className="text-red-600">{error}</p>:<Slideshow slides={slides}/>}<a className="mt-4 inline-block text-sm underline" href={`/client/${params.token}`}>← Back to portal</a></div></main>}
