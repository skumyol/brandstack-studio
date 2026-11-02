"""Small, deterministic Markdown helpers for editable studio exports."""
from __future__ import annotations
import math
import re
import unicodedata
from dataclasses import dataclass, field


@dataclass
class Block:
    kind: str
    text: str = ""
    level: int = 0
    rows: list[list[str]] = field(default_factory=list)


def table_cells(line: str) -> list[str]:
    return [part.strip() for part in line.strip().strip('|').split('|')]


def blocks(markdown: str) -> list[Block]:
    result: list[Block] = []
    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line.startswith('```'):
            code = []
            index += 1
            while index < len(lines) and not lines[index].strip().startswith('```'):
                code.append(lines[index]); index += 1
            result.append(Block('code', '\n'.join(code)))
        elif '|' in line and index+1 < len(lines) and len(table_cells(lines[index+1])) >= 2 and all(re.fullmatch(r':?-{3,}:?',cell) for cell in table_cells(lines[index+1])):
            rows = [table_cells(line)]
            index += 2
            while index < len(lines) and '|' in lines[index]:
                rows.append(table_cells(lines[index])); index += 1
            result.append(Block('table', rows=rows)); continue
        elif re.match(r'^#{1,6}\s',line):
            match = re.match(r'^(#{1,6})\s+(.*)',line)
            result.append(Block('heading',match[2],len(match[1])))
        elif re.match(r'^[-*+]\s',line):
            result.append(Block('bullet',line[2:].strip()))
        elif re.match(r'^\d+[.)]\s',line):
            result.append(Block('number',re.sub(r'^\d+[.)]\s+','',line)))
        elif line.startswith('> '):
            result.append(Block('quote',line[2:]))
        elif re.fullmatch(r'[-*_]{3,}',line):
            result.append(Block('rule'))
        else:
            result.append(Block('paragraph',line))
        index += 1
    return result


def plain_inline(text: str) -> str:
    text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'\1 (\2)',text)
    return re.sub(r'(\*\*|__|`|(?<!\w)\*|\*(?!\w))','',text)


def display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(char) in {'W','F'} else 1 for char in text)


def paginate_markdown(content: str, max_chars: int = 1000, max_lines: float = 10.5) -> list[str]:
    """Split without truncation, using conservative visual line estimates.

    Preserve every character. Long single paragraphs and CJK text must also
    continue onto additional slides, rather than overflowing or disappearing.
    """
    if not content:
        return ['']
    segments: list[str] = []
    for line in content.splitlines(keepends=True):
        while len(line) > max_chars or display_width(line) > 340:
            end = min(len(line), max_chars, 300)
            while display_width(line[:end]) > 340:
                end -= 1
            boundary = line.rfind(' ',0,end)
            if boundary > end//2:
                end = boundary+1
            segments.append(line[:end]); line = line[end:]
        if line:
            segments.append(line)
    pages: list[str] = []
    current = ''
    lines_used = 0.0
    for index, segment in enumerate(segments):
        cost = max(0.35, math.ceil(display_width(plain_inline(segment.rstrip()))/82)) + (0.3 if segment.strip() else 0)
        # A heading belongs with the first part of its explanation. Look ahead
        # through blank lines without removing or rewriting the source text.
        required_cost = cost
        required_chars = len(segment)
        if re.match(r'^\s*#{1,6}\s', segment):
            for following in segments[index+1:]:
                required_chars += len(following)
                required_cost += max(0.35, math.ceil(display_width(plain_inline(following.rstrip()))/82)) + (0.3 if following.strip() else 0)
                if following.strip():
                    break
        if current and (len(current)+required_chars>max_chars or lines_used+required_cost>max_lines):
            pages.append(current); current=''; lines_used=0
        current += segment
        lines_used += cost
    if current:
        pages.append(current)
    return pages or ['']
