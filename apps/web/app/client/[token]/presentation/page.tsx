"use client";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { Slideshow } from "@/components/client/Slideshow";
import { ClientPortalLayout } from "@/components/client/ClientPortalLayout";
import { useClientPresentation } from "@/lib/client-presentation";
export default function PresentationPage() {
  const { token } = useParams<{token:string}>();
  const {data,error,retry} = useClientPresentation(token);
  return <ClientPortalLayout branding={data?.view.branding}><main className="page-container max-w-[1160px]">
    <Link className="mb-8 inline-flex min-h-11 items-center gap-2 text-sm hover:underline" href={`/client/${token}`}><ArrowLeft size={16} aria-hidden="true" />Back to review</Link>
    {error ? <div className="studio-card p-8 text-ink"><h1 className="display-title text-4xl">We couldn't open the presentation.</h1><p role="alert" className="mt-4 text-sm text-muted">{error}</p><button className="studio-button mt-6" onClick={retry}>Retry presentation</button></div> : data ? <><p className="mb-5 text-xs uppercase tracking-[.14em]">{data.view.project_name} / Guided presentation</p><Slideshow key={token} slides={data.slides} /></> : <div role="status" className="rounded-lg border border-line bg-white p-8 text-ink"><p className="display-title text-4xl">Preparing the presentation.</p><p className="mt-4 text-sm text-muted">Bringing the shared directions together…</p></div>}
  </main></ClientPortalLayout>;
}
