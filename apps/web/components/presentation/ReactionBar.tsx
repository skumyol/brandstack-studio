"use client";
import { ThumbsUp, Heart, Hand, MessageCircle } from "lucide-react";
export function ReactionBar({ onReact, onRaiseHand, disabled=false }: { onReact: (reaction: string) => void; onRaiseHand: () => void; disabled?: boolean }) {
  return <div className="flex flex-wrap gap-2" aria-label="Presentation reactions">
    {[{value:'thumbs_up',label:'Like this direction',Icon:ThumbsUp},{value:'love',label:'Love this direction',Icon:Heart},{value:'question',label:'I have a question',Icon:MessageCircle}].map(({value,label,Icon})=><button key={value} disabled={disabled} className="flex h-11 w-11 items-center justify-center rounded-md border border-line text-ink hover:bg-stonepanel" aria-label={label} onClick={()=>onReact(value)}><Icon size={18} /></button>)}
    <button disabled={disabled} className="studio-button-secondary" onClick={onRaiseHand}><Hand size={16} aria-hidden="true" />Raise hand</button>
  </div>;
}
