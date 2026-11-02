"use client";
import { useEffect, useRef, useState } from "react";
import { Volume2, Square } from "lucide-react";
export function NarrationPlayer({ text }: { text: string }) {
  const active = useRef<SpeechSynthesisUtterance | null>(null);
  const [playing, setPlaying] = useState(false);
  const [supported, setSupported] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { setSupported(!!window.speechSynthesis && typeof SpeechSynthesisUtterance !== "undefined"); }, []);
  useEffect(() => { setPlaying(false); setError(""); return () => { active.current = null; window.speechSynthesis?.cancel(); }; }, [text]);
  function toggle() {
    if (!supported || !text.trim()) return;
    if (playing) { active.current = null; window.speechSynthesis.cancel(); setPlaying(false); return; }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    active.current = utterance;
    utterance.onend = () => { if (active.current === utterance) setPlaying(false); };
    utterance.onerror = event => { if (active.current !== utterance) return; setPlaying(false); if (!["canceled","interrupted"].includes(event.error)) setError("Audio could not start. You can read the narration below."); };
    window.speechSynthesis.speak(utterance); setPlaying(true);
  }
  return <div><button className="studio-button-secondary" disabled={!supported || !text.trim()} onClick={toggle} title={!supported ? "Audio narration is not available in this browser" : undefined}>{playing ? <Square size={16} aria-hidden="true" /> : <Volume2 size={16} aria-hidden="true" />}{playing ? "Stop narration" : "Play narration"}</button>{error && <p role="status" className="mt-2 text-xs">{error}</p>}</div>;
}
