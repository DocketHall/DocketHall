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
import { hasControlChars, isExternalHttpUrl } from './safeUrl.js';
import { isReadableColor, isValidLang, surfaceColor } from './richTextA11y.js';

function isSafeLinkUrl(raw) {
  const s = String(raw || '').trim();
  if (!s || hasControlChars(s) || s.startsWith('//') || s.includes('\\') || /%5c/i.test(s)) return false;
  return /^(https?:\/\/|mailto:|\/|#)/i.test(s);
}

function isSafeImageUrl(raw) {
  const s = String(raw || '').trim();
  if (!s || hasControlChars(s) || s.startsWith('//') || s.includes('\\') || /%5c/i.test(s)) return false;
  return /^(https?:\/\/|\/)/i.test(s);
}

function renderInline(text, keyPrefix = 'in', quote = false) {
  const src = String(text || '');
  const nodes = [];
  const tokenRe = /!\[([^\]]*)\]\(([^)\s]+)\)|\[([^\]]+)\]\(([^)\s]+)\)|\{color:([#a-zA-Z0-9]+)\}([^\n]+?)\{\/color\}|\*\*([^*\n]+)\*\*|\*([^*\n]+)\*|`([^`\n]+)`|\{lang:([a-zA-Z-]+)\}([^\n]+?)\{\/lang\}/g;
  let lastIdx = 0;
  let match;
  let idx = 0;

  while ((match = tokenRe.exec(src)) !== null) {
    if (match.index > lastIdx) {
      nodes.push(src.slice(lastIdx, match.index));
    }
    const key = `${keyPrefix}-${idx++}`;
    if (match[1] !== undefined || match[2] !== undefined) {
      const alt = match[1] || '';
      const imgUrl = match[2] || '';
      if (isSafeImageUrl(imgUrl)) {
        nodes.push(
          <img
            key={key}
            src={imgUrl}
            alt={alt}
            style={{ maxWidth: '100%', borderRadius: 6, margin: '.35rem 0', display: 'block' }}
          />
        );
      } else {
        nodes.push(match[0]);
      }
    } else if (match[3] !== undefined && match[4] !== undefined) {
      const label = match[3];
      const href = match[4];
      if (isSafeLinkUrl(href)) {
        const isExternal = isExternalHttpUrl(href);
        nodes.push(
          <a
            key={key}
            href={href}
            target={isExternal ? '_blank' : undefined}
            rel={isExternal ? 'noreferrer' : undefined}
          >
            {label}
          </a>
        );
      } else {
        nodes.push(label);
      }
    } else if (match[5] !== undefined && match[6] !== undefined) {
      const color = match[5].trim();
      const inner = renderInline(match[6], `${key}-c`, quote);
      // A colour that cannot be read on this background is ignored (WCAG 1.4.3).
      if (isReadableColor(color, surfaceColor(quote))) {
        nodes.push(<span key={key} style={{ color }}>{inner}</span>);
      } else {
        nodes.push(<React.Fragment key={key}>{inner}</React.Fragment>);
      }
    } else if (match[7] !== undefined) {
      nodes.push(<strong key={key}>{renderInline(match[7], `${key}-b`, quote)}</strong>);
    } else if (match[8] !== undefined) {
      nodes.push(<em key={key}>{renderInline(match[8], `${key}-i`, quote)}</em>);
    } else if (match[9] !== undefined) {
      nodes.push(<code key={key}>{match[9]}</code>);
    } else if (match[10] !== undefined) {
      const inner = renderInline(match[11], `${key}-l`, quote);
      nodes.push(isValidLang(match[10])
        ? <span key={key} lang={match[10]}>{inner}</span>
        : <React.Fragment key={key}>{inner}</React.Fragment>);
    }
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
function splitMultilineMarker(raw, kind) {
  const re = new RegExp(`\\{${kind}:([#a-zA-Z0-9-]+)\\}((?:(?!\\{\\/?${kind})[\\s\\S])*)\\{\\/${kind}\\}`, 'g');
  return raw.replace(re, (whole, value, inner, offset) => {
    if (!inner.includes('\n')) return whole;
    const startsLine = offset === 0 || raw[offset - 1] === '\n';
    return inner.split('\n').map((line, idx) => {
      if (!line.trim()) return line;
      const marker = idx > 0 || startsLine
        ? line.match(/^\s*(?:#{1,6}\s+|#{2,6}(?=[^\s#])|[-*•]\s+|\d+\.\s+|>\s?)?/)[0]
        : '';
      const rest = line.slice(marker.length);
      return rest ? `${marker}{${kind}:${value}}${rest}{/${kind}}` : line;
    }).join('\n');
  });
}

function parseHeadingLine(trimmed) {
  const wrapped = trimmed.match(/^\{(color|lang):([#a-zA-Z0-9-]+)\}(#{1,6})\s*(.+?)\{\/\1\}$/);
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

function renderLinesWithBreaks(lines, keyPrefix, quote) {
  const out = [];
  lines.forEach((line, idx) => {
    if (idx > 0) out.push(<br key={`${keyPrefix}-br-${idx}`} />);
    out.push(...renderInline(line, `${keyPrefix}-l-${idx}`, quote));
  });
  return out;
}

export default function RichTextContent({ text, className = '', style = {} }) {
  const raw = splitMultilineMarker(splitMultilineMarker(String(text || '').replace(/\r\n/g, '\n'), 'color'), 'lang');
  if (!raw.trim()) return null;

  const lines = raw.split('\n');
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    if (/^([-*_])\1{2,}$/.test(trimmed)) {
      blocks.push(<hr key={`hr-${i}`} />);
      i += 1;
      continue;
    }

    const headingMatch = parseHeadingLine(trimmed);
    if (headingMatch) {
      const { level, text: headingText } = headingMatch;
      const content = renderInline(headingText, `hd-${i}`);
      if (level === 1) blocks.push(<h2 key={`h-${i}`}>{content}</h2>);
      else if (level === 2) blocks.push(<h3 key={`h-${i}`}>{content}</h3>);
      else if (level === 3) blocks.push(<h4 key={`h-${i}`}>{content}</h4>);
      else if (level === 4) blocks.push(<h5 key={`h-${i}`}>{content}</h5>);
      else blocks.push(<h6 key={`h-${i}`}>{content}</h6>);
      i += 1;
      continue;
    }

    if (trimmed.startsWith('>')) {
      const quoteLines = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
        i += 1;
      }
      blocks.push(
        <blockquote key={`bq-${i}`}>
          {renderLinesWithBreaks(quoteLines, `bq-${i}`, true)}
        </blockquote>
      );
      continue;
    }

    if (/^[-*•]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ''));
        i += 1;
      }
      blocks.push(
        <ul key={`ul-${i}`}>
          {items.map((item, idx) => (
            <li key={`uli-${i}-${idx}`}>{renderInline(item, `uli-${i}-${idx}`)}</li>
          ))}
        </ul>
      );
      continue;
    }

    if (/^\d+\.\s+/.test(trimmed)) {
      const items = [];
      const start = parseInt(trimmed, 10);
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
      blocks.push(
        <ol key={`ol-${i}`} start={start === 1 ? undefined : start}>
          {items.map((item, idx) => (
            <li key={`oli-${i}-${idx}`}>{renderInline(item, `oli-${i}-${idx}`)}</li>
          ))}
        </ol>
      );
      continue;
    }

    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() !== '' &&
      !parseHeadingLine(lines[i].trim()) &&
      !/^[-*•]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim()) &&
      !lines[i].trim().startsWith('>') &&
      !/^([-*_])\1{2,}$/.test(lines[i].trim())
    ) {
      paraLines.push(lines[i]);
      i += 1;
    }
    blocks.push(
      <p key={`p-${i}`}>
        {renderLinesWithBreaks(paraLines, `p-${i}`)}
      </p>
    );
  }

  return (
    <div className={`rich-content${className ? ` ${className}` : ''}`} style={style}>
      {blocks}
    </div>
  );
}
