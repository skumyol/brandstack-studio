"use client";
import { useEffect, useState } from "react";
export function NarrationPlayer({ text }: { text: string }) {
  const [playing, setPlaying] = useState(false);
  useEffect(() => () => window.speechSynthesis?.cancel(), []);
  function toggle() {
    if (!window.speechSynthesis) return;
    if (playing) { window.speechSynthesis.cancel(); setPlaying(false); return; }
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.onend = () => setPlaying(false);
    window.speechSynthesis.speak(utterance); setPlaying(true);
  }
  return <button className="studio-button-secondary text-xs" onClick={toggle}>{playing ? "Stop narration" : "Play narration"}</button>;
}
