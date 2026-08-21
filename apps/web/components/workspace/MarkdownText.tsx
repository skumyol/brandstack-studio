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
      nodes.push(<code key={key++} className="rounded bg-stonepanel px-1 py-0.5 text-[10px] font-mono">{match[4]}</code>);
    } else if (match[5] && match[6]) {
      nodes.push(<a key={key++} href={match[6]} target="_blank" rel="noopener noreferrer" className="text-accent underline">{match[5]}</a>);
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
  let codeBlock: string[] | null = null;
  let key = 0;

  function flushList() {
    if (listItems.length > 0) {
      elements.push(
        <ul key={key++} className="ml-4 list-disc space-y-0.5">
          {listItems.map((item, i) => (
            <li key={i}>{renderInline(item)}</li>
          ))}
        </ul>
      );
      listItems = [];
    }
  }

  function flushCodeBlock() {
    if (codeBlock) {
      elements.push(
        <pre key={key++} className="overflow-x-auto rounded-lg bg-ink/90 p-2.5 text-[11px] text-paper font-mono">
          {codeBlock.join("\n")}
        </pre>
      );
      codeBlock = null;
    }
  }

  for (const line of lines) {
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
      listItems.push(trimmed.slice(2));
      continue;
    }

    if (/^\d+\.\s/.test(trimmed)) {
      listItems.push(trimmed.replace(/^\d+\.\s/, ""));
      continue;
    }

    flushList();

    if (trimmed.startsWith("### ")) {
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
      elements.push(<p key={key++} className="leading-5">{renderInline(line)}</p>);
    }
  }

  flushList();
  flushCodeBlock();

  return <div className={className}>{elements}</div>;
}
