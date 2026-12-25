/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React from 'react';
import type { CSSProperties, ReactElement, ReactNode } from 'react';
import { hasControlChars, isExternalHttpUrl, sameSiteImageSrc } from './safeUrl.js';
import { isReadableColor, isValidLang, surfaceColor } from './richTextA11y.js';

function isSafeLinkUrl(raw: unknown) {
  const s = String(raw || '').trim();
  if (!s || hasControlChars(s) || s.startsWith('//') || s.includes('\\') || /%5c/i.test(s)) return false;
  return /^(https?:\/\/|mailto:|\/|#)/i.test(s);
}

function renderImage(match: RegExpExecArray, key: string) {
  const alt = match[1] || '';
  const imgUrl = sameSiteImageSrc(match[2]);
  if (!imgUrl) return match[0];
  return (
    <img
      key={key}
      src={imgUrl}
      alt={alt}
    />
  );
}

function renderLink(label: string, href: string, key: string) {
  if (!isSafeLinkUrl(href)) return label;
  const isExternal = isExternalHttpUrl(href);
  return (
    <a
      key={key}
      href={href}
      target={isExternal ? '_blank' : undefined}
      rel={isExternal ? 'noreferrer' : undefined}
    >
      {label}
    </a>
  );
}

function renderColor(color: string, text: string, key: string, quote: boolean): ReactElement {
  const inner = renderInline(text, `${key}-c`, quote);
  // A colour that cannot be read on this background is ignored (WCAG 1.4.3).
  if (isReadableColor(color, surfaceColor(quote))) {
    return <span key={key} style={{ color }}>{inner}</span>;
  }
  return <React.Fragment key={key}>{inner}</React.Fragment>;
}

function renderLang(lang: string, text: string, key: string, quote: boolean): ReactElement {
  const inner = renderInline(text, `${key}-l`, quote);
  return isValidLang(lang)
    ? <span key={key} lang={lang}>{inner}</span>
    : <React.Fragment key={key}>{inner}</React.Fragment>;
}

/** The node for one match of the inline pattern in `renderInline`. */
function renderToken(match: RegExpExecArray, key: string, quote: boolean): ReactNode {
  if (match[1] !== undefined || match[2] !== undefined) return renderImage(match, key);
  if (match[3] !== undefined && match[4] !== undefined) return renderLink(match[3], match[4], key);
  if (match[5] !== undefined && match[6] !== undefined) return renderColor(match[5].trim(), match[6], key, quote);
  if (match[7] !== undefined) return <strong key={key}>{renderInline(match[7], `${key}-b`, quote)}</strong>;
  if (match[8] !== undefined) return <em key={key}>{renderInline(match[8], `${key}-i`, quote)}</em>;
  if (match[9] !== undefined) return <code key={key}>{match[9]}</code>;
  return renderLang(match[10], match[11], key, quote);
}

function renderInline(text: unknown, keyPrefix = 'in', quote = false): ReactNode[] {
  const src = String(text || '');
  const nodes: ReactNode[] = [];
  // Each marker is read no further than the next one of its kind, so a long line of unclosed ones cannot freeze the page.
  const tokenRe = /!\[([^[\]]*)\]\(((?:(?!\]\()[^)\s])+)\)|\[([^[\]]+)\]\(((?:(?!\]\()[^)\s])+)\)|\{color:([#a-zA-Z0-9]+)\}((?:(?!\{\/?color[:}])[^\n])+)\{\/color\}|\*\*([^*\n]+)\*\*|\*([^*\n]+)\*|`([^`\n]+)`|\{lang:([a-zA-Z-]+)\}((?:(?!\{\/?lang[:}])[^\n])+)\{\/lang\}/g;
  let lastIdx = 0;
  let match;
  let idx = 0;

  while ((match = tokenRe.exec(src)) !== null) {
    if (match.index > lastIdx) {
      nodes.push(src.slice(lastIdx, match.index));
    }
    nodes.push(renderToken(match, `${keyPrefix}-${idx++}`, quote));
    lastIdx = tokenRe.lastIndex;
  }

  if (lastIdx < src.length) {
    nodes.push(src.slice(lastIdx));
  }
  return nodes;
}

/**
 * Colour and language markers may span several lines, but lines are rendered one at a time.
 * Re-wrap each line on its own, inside any list, quote or heading marker.
 */
function splitMultilineMarker(raw: string, kind: 'color' | 'lang') {
  const re = new RegExp(`\\{${kind}:([#a-zA-Z0-9-]+)\\}((?:(?!\\{\\/?${kind})[\\s\\S])*)\\{\\/${kind}\\}`, 'g');
  return raw.replace(re, (whole: string, value: string, inner: string, offset: number) => {
    if (!inner.includes('\n')) return whole;
    const startsLine = offset === 0 || raw[offset - 1] === '\n';
    return inner.split('\n').map((line, idx) => {
      if (!line.trim()) return line;
      const marker = idx > 0 || startsLine
        ? line.match(/^\s*(?:#{1,6}\s+|#{2,6}(?=[^\s#])|[-*•]\s+|\d+\.\s+|>\s?)?/)![0] // every part is optional, so it matches
        : '';
      const rest = line.slice(marker.length);
      return rest ? `${marker}{${kind}:${value}}${rest}{/${kind}}` : line;
    }).join('\n');
  });
}

function parseHeadingLine(trimmed: string) {
  const wrapped = trimmed.match(/^\{(color|lang):([#a-zA-Z0-9-]+)\}(#{1,6})\s*(\S.*?)\{\/\1\}$/);
  if (wrapped) {
    const [, kind, value, hashes, rest] = wrapped;
    if (hashes.length > 1 || /^\s/.test(trimmed.slice(kind.length + value.length + 3 + hashes.length))) {
      return { level: hashes.length, text: `{${kind}:${value}}${rest}{/${kind}}` };
    }
  }
  const spaced = trimmed.match(/^(#{1,6})\s+(.+)$/);
  if (spaced) return { level: spaced[1].length, text: spaced[2] };
  const unspaced = trimmed.match(/^(#{2,6})([^\s#].*)$/);
  if (unspaced) return { level: unspaced[1].length, text: unspaced[2] };
  return null;
}

function renderLinesWithBreaks(lines: string[], keyPrefix: string, quote?: boolean) {
  const out: ReactNode[] = [];
  lines.forEach((line, idx) => {
    if (idx > 0) out.push(<br key={`${keyPrefix}-br-${idx}`} />);
    out.push(...renderInline(line, `${keyPrefix}-l-${idx}`, quote));
  });
  return out;
}

const RULE_LINE = /^([-*_])\1{2,}$/;
const BULLET = /^[-*•]\s+/;
const NUMBERED = /^\d+\.\s+/;

/*
 * Each block reader below takes the lines and the index it starts at, and returns
 * `{ block, next }`, where `next` is the first line it did not use.
 */

function headingBlock({ level, text }: { level: number; text: string }, i: number) {
  const content = renderInline(text, `hd-${i}`);
  // The page already has the h1, so "#" starts at h2.
  const Tag = `h${Math.min(level + 1, 6)}` as 'h2'; // h2 to h6, which take the same children
  return { block: <Tag key={`h-${i}`}>{content}</Tag>, next: i + 1 };
}

function quoteBlock(lines: string[], i: number) {
  const quoteLines: string[] = [];
  while (i < lines.length && lines[i].trim().startsWith('>')) {
    quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
    i += 1;
  }
  const block = (
    <blockquote key={`bq-${i}`}>
      {renderLinesWithBreaks(quoteLines, `bq-${i}`, true)}
    </blockquote>
  );
  return { block, next: i };
}

function bulletBlock(lines: string[], i: number) {
  const items: string[] = [];
  while (i < lines.length && BULLET.test(lines[i].trim())) {
    items.push(lines[i].trim().replace(BULLET, ''));
    i += 1;
  }
  const block = (
    <ul key={`ul-${i}`}>
      {items.map((item, idx) => (
        <li key={`uli-${i}-${idx}`}>{renderInline(item, `uli-${i}-${idx}`)}</li>
      ))}
    </ul>
  );
  return { block, next: i };
}

function numberedBlock(lines: string[], i: number) {
  const items: string[] = [];
  const start = parseInt(lines[i].trim(), 10);
  let previous = start;
  while (i < lines.length) {
    // Blank lines between steps do not end the list, unless the numbering starts over.
    let next = i;
    while (next < lines.length && !lines[next].trim()) next += 1;
    const step = next < lines.length ? lines[next].trim().match(/^(\d+)\.\s+(.*)$/) : null;
    if (!step) break;
    const number = Number(step[1]);
    if (next > i && number === 1 && previous !== 1) break;
    items.push(step[2]);
    previous = number;
    i = next + 1;
  }
  const block = (
    <ol key={`ol-${i}`} start={start === 1 ? undefined : start}>
      {items.map((item, idx) => (
        <li key={`oli-${i}-${idx}`}>{renderInline(item, `oli-${i}-${idx}`)}</li>
      ))}
    </ol>
  );
  return { block, next: i };
}

function continuesParagraph(line: string) {
  const trimmed = line.trim();
  return trimmed !== ''
    && !parseHeadingLine(trimmed)
    && !BULLET.test(trimmed)
    && !NUMBERED.test(trimmed)
    && !trimmed.startsWith('>')
    && !RULE_LINE.test(trimmed);
}

function paragraphBlock(lines: string[], i: number) {
  const paraLines: string[] = [];
  while (i < lines.length && continuesParagraph(lines[i])) {
    paraLines.push(lines[i]);
    i += 1;
  }
  const block = (
    <p key={`p-${i}`}>
      {renderLinesWithBreaks(paraLines, `p-${i}`)}
    </p>
  );
  return { block, next: i };
}

/** The block that starts at line `i`, which is not blank. */
function readBlock(lines: string[], i: number) {
  const trimmed = lines[i].trim();
  if (RULE_LINE.test(trimmed)) return { block: <hr key={`hr-${i}`} />, next: i + 1 };
  const heading = parseHeadingLine(trimmed);
  if (heading) return headingBlock(heading, i);
  if (trimmed.startsWith('>')) return quoteBlock(lines, i);
  if (BULLET.test(trimmed)) return bulletBlock(lines, i);
  if (NUMBERED.test(trimmed)) return numberedBlock(lines, i);
  return paragraphBlock(lines, i);
}

export default function RichTextContent({ text, className = '', style = {} }: { text?: string | null; className?: string; style?: CSSProperties }) {
  // Every kind of line break counts: `.` in the patterns above matches none of them.
  const lineBreaks = /\r\n?|[\u2028\u2029]/g;
  const raw = splitMultilineMarker(splitMultilineMarker(String(text || '').replace(lineBreaks, '\n'), 'color'), 'lang');
  if (!raw.trim()) return null;

  const lines = raw.split('\n');
  const blocks: ReactElement[] = [];
  let i = 0;

  while (i < lines.length) {
    if (!lines[i].trim()) {
      i += 1;
      continue;
    }
    const { block, next } = readBlock(lines, i);
    blocks.push(block);
    i = next;
  }

  return (
    <div className={`rich-content${className ? ` ${className}` : ''}`} style={style}>
      {blocks}
    </div>
  );
}
