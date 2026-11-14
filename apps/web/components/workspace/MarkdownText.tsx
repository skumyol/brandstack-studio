"use client";
import React from "react";

// HEX colours: 6-digit, or 3-digit containing a letter (so "#123" stays a number).
const HEX_PATTERN = /#(?:[0-9a-fA-F]{6}|(?=[0-9a-fA-F]{0,2}[a-fA-F])[0-9a-fA-F]{3})(?![0-9a-zA-Z])/g;

/** Plain text with a colour chip in front of every HEX value. */
function withSwatches(text: string, keyPrefix: string): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  let last = 0;
  let m: RegExpExecArray | null;
  HEX_PATTERN.lastIndex = 0;
  while ((m = HEX_PATTERN.exec(text)) !== null) {
    if (m.index > 0 && /[\w&]/.test(text[m.index - 1])) continue; // e.g. URL fragments, HTML entities
    if (m.index > last) out.push(text.slice(last, m.index));
    out.push(
      <span key={`${keyPrefix}-${m.index}`} className="inline-flex items-baseline gap-1 whitespace-nowrap">
        <span aria-hidden="true" className="relative top-[1px] inline-block h-3 w-3 shrink-0 rounded-sm border border-black/15" style={{ backgroundColor: m[0] }} />
        <span className="font-mono text-[0.92em]">{m[0].toUpperCase()}</span>
      </span>
    );
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const TYPEFACE_LINE = /^(?:[-*]\s+)?(?:\*\*)?(?:primary |secondary |display |body |heading |headline |supporting )?(?:typeface|font|type family)(?:\*\*)?\s*:\s*(?:\*\*)?\s*(\p{L}[\p{L}0-9 .'-]{1,40}?)(?:\*\*)?\s*(?:$|[(,;—–]| - )/iu;

/** Font name from a line like "**Primary typeface:** Freight Text (serif)". */
export function typefaceFromLine(line: string): string | null {
  const m = TYPEFACE_LINE.exec(line.trim());
  return m ? m[1].trim() : null;
}

function TypeSpecimen({ family }: { family: string }) {
  const stack = `"${family.replace(/"/g, "")}", Georgia, serif`;
  return (
    <div className="my-1.5 rounded-md border border-line bg-white px-3 py-2" aria-label={`Type specimen for ${family}`}>
      <p className="truncate text-2xl leading-tight" style={{ fontFamily: stack }}>Aa Bb Rr 0123</p>
      <p className="mt-0.5 truncate text-sm" style={{ fontFamily: stack }}>The quick harbour light on brass and linen.</p>
      <p className="mt-1 text-[11px] text-muted">Preview of {family}. Shows a fallback serif if the font isn&apos;t installed on this device.</p>
    </div>
  );
}

function renderInline(text: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  // Match **bold**, *italic*, `code`, [link](url)
  const regex = /(\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`|\[(.+?)\]\((.+?)\))/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(...withSwatches(text.slice(lastIndex, match.index), `t${key++}`));
    }
    if (match[2]) {
      nodes.push(<strong key={key++} className="font-semibold">{match[2]}</strong>);
    } else if (match[3]) {
      nodes.push(<em key={key++}>{match[3]}</em>);
    } else if (match[4]) {
      nodes.push(<code key={key++} className="rounded bg-stonepanel px-1 py-0.5 text-xs font-mono">{match[4]}</code>);
    } else if (match[5] && match[6]) {
      nodes.push(<a key={key++} href={/^(https?:|mailto:|\/|#)/i.test(match[6]) ? match[6] : undefined} target="_blank" rel="noopener noreferrer" className="text-accent underline">{match[5]}</a>);
    }
    lastIndex = regex.lastIndex;
  }
  if (lastIndex < text.length) {
    nodes.push(...withSwatches(text.slice(lastIndex), `t${key++}`));
  }
  return nodes;
}

export function MarkdownText({ content, className }: { content: string; className?: string }) {
  const lines = content.split("\n");
  const elements: React.ReactNode[] = [];
  let listItems: string[] = [];
  let ordered = false;
  let codeBlock: string[] | null = null;
  let key = 0;

  function flushList() {
    if (listItems.length > 0) {
      const List = ordered ? "ol" : "ul";
      elements.push(<List key={key++} className={`ml-5 space-y-1 ${ordered ? "list-decimal" : "list-disc"}`}>{listItems.map((item,i)=><li key={i}>{renderInline(item)}</li>)}</List>);
      listItems = [];
    }
  }

  function flushCodeBlock() {
    if (codeBlock) {
      elements.push(
        <pre key={key++} className="overflow-x-auto rounded-lg bg-ink/90 p-2.5 text-xs text-paper font-mono">
          {codeBlock.join("\n")}
        </pre>
      );
      codeBlock = null;
    }
  }

  for (let lineIndex=0; lineIndex<lines.length; lineIndex++) {
    const line=lines[lineIndex];
    if (codeBlock) {
      if (line.trim() === "```") {
        flushCodeBlock();
      } else {
        codeBlock.push(line);
      }
      continue;
    }

    if (line.trim().startsWith("```")) {
      flushList();
      codeBlock = [];
      continue;
    }

    const trimmed = line.trim();
    const typeface = typefaceFromLine(trimmed);

    if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      if (ordered) flushList();
      ordered = false;
      listItems.push(trimmed.slice(2));
      if (typeface) { flushList(); elements.push(<TypeSpecimen key={key++} family={typeface} />); }
      continue;
    }

    if (/^\d+\.\s/.test(trimmed)) {
      if (!ordered) flushList();
      ordered = true;
      listItems.push(trimmed.replace(/^\d+\.\s/, ""));
      continue;
    }

    flushList();

    const cells = (row:string) => row.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(value=>value.trim());
    const nextLine=lines[lineIndex+1] || "";
    if (trimmed.includes("|") && cells(nextLine).length>=2 && cells(nextLine).every(cell=>/^:?-{3,}:?$/.test(cell))) {
      const headers=cells(trimmed);
      const rows:string[][]=[];
      lineIndex+=2;
      while (lineIndex<lines.length && lines[lineIndex].trim().includes("|") && lines[lineIndex].trim()) { rows.push(cells(lines[lineIndex])); lineIndex++; }
      lineIndex--;
      elements.push(<div key={key++} className="my-4 max-w-full overflow-x-auto rounded-md border border-line" tabIndex={0} role="region" aria-label="Strategy table"><table className="w-full border-collapse text-left text-sm"><thead className="bg-stonepanel"><tr>{headers.map((header,i)=><th key={i} scope="col" className="border-b border-line px-4 py-3 font-medium">{renderInline(header)}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={i}>{headers.map((_,j)=><td key={j} className="border-b border-line px-4 py-3 align-top">{renderInline(row[j]||"")}</td>)}</tr>)}</tbody></table></div>);
    } else if (trimmed.startsWith("> ")) {
      elements.push(<blockquote key={key++} className="my-3 border-l-2 border-accent pl-4 italic">{renderInline(trimmed.slice(2))}</blockquote>);
    } else if (trimmed.startsWith("### ")) {
      elements.push(<h4 key={key++} className="mt-3 text-[13px] font-semibold">{renderInline(trimmed.slice(4))}</h4>);
    } else if (trimmed.startsWith("## ")) {
      elements.push(<h3 key={key++} className="display-title mt-4 text-lg">{renderInline(trimmed.slice(3))}</h3>);
    } else if (trimmed.startsWith("# ")) {
      elements.push(<h2 key={key++} className="display-title mt-4 text-2xl">{renderInline(trimmed.slice(2))}</h2>);
    } else if (trimmed === "---") {
      elements.push(<hr key={key++} className="my-2 border-line" />);
    } else if (trimmed === "") {
      elements.push(<div key={key++} className="h-2" />);
    } else {
      elements.push(<p key={key++} className="break-words leading-6">{renderInline(line)}</p>);
      if (typeface) elements.push(<TypeSpecimen key={key++} family={typeface} />);
    }
  }

  flushList();
  flushCodeBlock();

  return <div className={className}>{elements}</div>;
}
