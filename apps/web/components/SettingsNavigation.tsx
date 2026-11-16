"use client";

import { useEffect, useId, useRef, useState } from "react";

const sections = [
  { id: "branding-title", label: "Studio" },
  { id: "team-section", label: "Team", organization: true },
  { id: "styles-title", label: "Deck styles", organization: true },
  { id: "templates-title", label: "Templates", organization: true },
  { id: "provider-keys-title", label: "AI connections" },
  { id: "agent-settings-title", label: "AI team" },
  { id: "prompt-overrides-title", label: "Prompts" },
];

export function SettingsNavigation({ hasOrganization }: { hasOrganization: boolean }) {
  const [active, setActive] = useState("branding-title");
  const pickerId = useId();
  const navigation = useRef<HTMLElement>(null);
  const pendingDestination = useRef<string | null>(null);
  const available = sections.filter(section => !section.organization || hasOrganization);
  function alignDestination() {
    const id = pendingDestination.current;
    if (id && navigation.current?.isConnected && window.location.hash === `#${id}`) {
      document.getElementById(id)?.scrollIntoView({ block: "start", behavior: "instant" });
    }
  }
  function jump(id: string) {
    pendingDestination.current = id;
    setActive(id);
    window.location.hash = id;
    requestAnimationFrame(alignDestination);
  }
  useEffect(() => {
    const update = () => {
      const id = window.location.hash.slice(1);
      setActive(sections.some(section => section.id === id && (!section.organization || hasOrganization)) ? id : "branding-title");
    };
    update();
    const onHashChange = () => {
      update();
      pendingDestination.current = window.location.hash.slice(1);
      requestAnimationFrame(alignDestination);
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, [hasOrganization]);
  useEffect(() => {
    pendingDestination.current = window.location.hash.slice(1) || null;
    const container = navigation.current?.parentElement;
    const observer = new ResizeObserver(alignDestination);
    if (container) observer.observe(container);
    // Follow late-loading sections until the user deliberately moves or interacts.
    const cancel = () => { pendingDestination.current = null; };
    const events = ["wheel", "touchstart", "pointerdown", "keydown"] as const;
    for (const event of events) window.addEventListener(event, cancel, { passive: true });
    return () => {
      observer.disconnect();
      pendingDestination.current = null;
      for (const event of events) window.removeEventListener(event, cancel);
    };
  }, []);

  return <nav ref={navigation} aria-label="Settings sections" className="settings-section-nav">
    <div className="settings-section-links">{available.map(section => <a key={section.id} href={`#${section.id}`} aria-current={active === section.id ? "location" : undefined} onClick={event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      jump(section.id);
    }}>{section.label}</a>)}</div>
    <div className="settings-section-picker">
      <label htmlFor={pickerId} className="sr-only">Settings section</label>
      <select id={pickerId} className="input" value={active} onChange={event => jump(event.target.value)}>{available.map(section => <option key={section.id} value={section.id}>{section.label}</option>)}</select>
    </div>
  </nav>;
}
