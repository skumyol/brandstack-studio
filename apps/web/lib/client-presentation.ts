"use client";
import { useEffect, useState } from "react";
import { api } from "./api";
import type { ClientSlide } from "@/components/client/Slideshow";
export type PresentationView = { project_name: string; branding: { logo_url: string; primary_color: string; secondary_color: string; font: string } };
export function useClientPresentation(token: string) {
  const [data, setData] = useState<{slides:ClientSlide[];view:PresentationView} | null>(null);
  const [error, setError] = useState("");
  const [attempt,setAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false;
    setError(""); setData(null);
    Promise.all([api<ClientSlide[]>(`/client/${token}/presentation`),api<PresentationView>(`/client/${token}`)]).then(([slides,view]) => { if (!cancelled) setData({slides,view}); }).catch(err => { if (!cancelled) setError(err instanceof Error ? err.message : "Could not load the presentation. Please try again."); });
    return () => { cancelled = true; };
  },[token,attempt]);
  return {data,error,retry:() => setAttempt(value=>value+1)};
}
