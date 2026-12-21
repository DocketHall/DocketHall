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

function isSafeColor(raw) {
  const s = String(raw || '').trim();
  return /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(s) || /^[a-z]{3,20}$/i.test(s);
}

function renderInline(text, keyPrefix = 'in') {
  const src = String(text || '');
  const nodes = [];
  const tokenRe = /!\[([^\]]*)\]\(([^)\s]+)\)|\[([^\]]+)\]\(([^)\s]+)\)|\{color:([#a-zA-Z0-9]+)\}([^\n]+?)\{\/color\}|\*\*([^*\n]+)\*\*|\*([^*\n]+)\*|`([^`\n]+)`/g;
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
            alt={alt || 'Embedded article image'}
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
      const inner = renderInline(match[6], `${key}-c`);
      if (isSafeColor(color)) {
        nodes.push(<span key={key} style={{ color }}>{inner}</span>);
      } else {
        nodes.push(<React.Fragment key={key}>{inner}</React.Fragment>);
      }
    } else if (match[7] !== undefined) {
      nodes.push(<strong key={key}>{renderInline(match[7], `${key}-b`)}</strong>);
    } else if (match[8] !== undefined) {
      nodes.push(<em key={key}>{renderInline(match[8], `${key}-i`)}</em>);
    } else if (match[9] !== undefined) {
      nodes.push(<code key={key}>{match[9]}</code>);
    }
    lastIdx = tokenRe.lastIndex;
  }

  if (lastIdx < src.length) {
    nodes.push(src.slice(lastIdx));
  }
  return nodes;
}

/**
 * Colour markers may span several lines, but lines are rendered one at a time.
 * Re-wrap each line on its own, inside any list, quote or heading marker.
 */
function splitMultilineColors(raw) {
  return raw.replace(/\{color:([#a-zA-Z0-9]+)\}((?:(?!\{\/?color)[\s\S])*)\{\/color\}/g, (whole, color, inner, offset) => {
    if (!inner.includes('\n')) return whole;
    const startsLine = offset === 0 || raw[offset - 1] === '\n';
    return inner.split('\n').map((line, idx) => {
      if (!line.trim()) return line;
      const marker = idx > 0 || startsLine
        ? line.match(/^\s*(?:#{1,3}\s+|#{2,3}(?=[^\s#])|[-*•]\s+|\d+\.\s+|>\s?)?/)[0]
        : '';
      const rest = line.slice(marker.length);
      return rest ? `${marker}{color:${color}}${rest}{/color}` : line;
    }).join('\n');
  });
}

function parseHeadingLine(trimmed) {
  const colored = trimmed.match(/^\{color:([#a-zA-Z0-9]+)\}(#{1,3})\s*(.+?)\{\/color\}$/);
  if (colored && (colored[2].length > 1 || /^\s/.test(trimmed.slice(colored[1].length + 8 + colored[2].length)))) {
    return { level: colored[2].length, text: `{color:${colored[1]}}${colored[3]}{/color}` };
  }
  const spaced = trimmed.match(/^(#{1,3})\s+(.+)$/);
  if (spaced) return { level: spaced[1].length, text: spaced[2] };
  const unspaced = trimmed.match(/^(#{2,3})([^\s#].*)$/);
  if (unspaced) return { level: unspaced[1].length, text: unspaced[2] };
  return null;
}

function renderLinesWithBreaks(lines, keyPrefix) {
  const out = [];
  lines.forEach((line, idx) => {
    if (idx > 0) out.push(<br key={`${keyPrefix}-br-${idx}`} />);
    out.push(...renderInline(line, `${keyPrefix}-l-${idx}`));
  });
  return out;
}

export default function RichTextContent({ text, className = '', style = {} }) {
  const raw = splitMultilineColors(String(text || '').replace(/\r\n/g, '\n'));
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
      else blocks.push(<h4 key={`h-${i}`}>{content}</h4>);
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
          {renderLinesWithBreaks(quoteLines, `bq-${i}`)}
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
