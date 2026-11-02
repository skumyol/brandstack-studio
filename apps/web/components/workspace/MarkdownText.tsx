"use client";
import React from "react";

function renderInline(text: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  // Match **bold**, *italic*, `code`, [link](url)
  const regex = /(\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`|\[(.+?)\]\((.+?)\))/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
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
    nodes.push(text.slice(lastIndex));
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

    if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      if (ordered) flushList();
      ordered = false;
      listItems.push(trimmed.slice(2));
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
      elements.push(<h4 key={key++} className="mt-2 text-xs font-semibold">{renderInline(trimmed.slice(4))}</h4>);
    } else if (trimmed.startsWith("## ")) {
      elements.push(<h3 key={key++} className="mt-2 text-sm font-semibold">{renderInline(trimmed.slice(3))}</h3>);
    } else if (trimmed.startsWith("# ")) {
      elements.push(<h2 key={key++} className="mt-2 text-sm font-bold">{renderInline(trimmed.slice(2))}</h2>);
    } else if (trimmed === "---") {
      elements.push(<hr key={key++} className="my-2 border-line" />);
    } else if (trimmed === "") {
      elements.push(<div key={key++} className="h-2" />);
    } else {
      elements.push(<p key={key++} className="break-words leading-6">{renderInline(line)}</p>);
    }
  }

  flushList();
  flushCodeBlock();

  return <div className={className}>{elements}</div>;
}
