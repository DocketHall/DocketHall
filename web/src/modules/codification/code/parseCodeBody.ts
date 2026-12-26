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


import { sameSiteImageSrc } from '../../../core/safeUrl.js';
import { slugifyAnchor } from './slug.js';
import type {
  ArticleBlock, ClauseBlock, CodeBlock, ImageBlock, SubsectionBlock, SubsectionEntry, TableBlock, TextBlock,
} from '../types.js';

const IMAGE_BLOCK_RE = /^!\[([^\]]*)\]\(([^)\s]+)\)(?:\r?\n\*([^*\r\n]+)\*)?$/;

const MINOR_WORDS = new Set(['a', 'an', 'and', 'as', 'at', 'by', 'for', 'from', 'in', 'of', 'on', 'or', 'the', 'to', 'with']);

function toReadableHeading(raw: string) {
  const clean = String(raw || '').replace(/[.:]+$/, '').replace(/\s+/g, ' ').trim();
  if (!clean) return '';
  if (clean !== clean.toUpperCase()) return clean;
  const words = clean.split(' ');
  return words
    .map((w, idx) => {
      const lw = w.toLowerCase();
      if (idx > 0 && idx < words.length - 1 && MINOR_WORDS.has(lw)) return lw;
      return w.charAt(0).toUpperCase() + w.slice(1).toLowerCase();
    })
    .join(' ');
}

const ARTICLE_BLOCK_RE = /^(ARTICLE|DIVISION|PART)\s+([IVXLCM0-9]+)\.?\s*(?:[-–—.]\s*)?(.*)$/i;
const SUBSECTION_PUNCT_RE = /^((?:Sec(?:tion)?\.?|§)\s*[0-9]+(?:[-.][0-9A-Za-z]+)*|\d{1,3}\.\d{1,3}\.\d{1,4}[A-Za-z]?|\d{1,4}[A-Za-z]?\.\d{2,4}[A-Za-z]?|\d{1,3}-\d{1,4}[A-Za-z]?)\.?\s+([A-Z][A-Za-z0-9\s,&/'()-]{1,90}?[.:])\s*(.*)$/;
const SUBSECTION_CAPS_RE = /^(\d{1,3}\.\d{1,3}\.\d{1,4}[A-Za-z]?|\d{1,4}[A-Za-z]?\.\d{2,4}[A-Za-z]?|\d{1,3}-\d{1,4}[A-Za-z]?)\.?\s+([A-Z][A-Z0-9\s,&/'()-]{2,80}?)(?:\s+(?=[A-Z][a-z])(.*)|$)$/;
const SUBD_HEAD_RE = /^(Subd(?:ivision)?\.?\s*\d+[A-Za-z]?)\.?\s+([A-Z][A-Za-z0-9\s,&/'()-]{1,80}?[.:])\s*(.*)$/i;
const HISTORY_BLOCK_RE = /^["'(]?(?:AMENDED|ADOPTED|ENACTED|REPEALED|ADDED|UPDATED)\s+BY\s+ORD|^\((?:Ord\.?|Code\s+\d{4}|Prior\s+Code|Res\.?|State\s+Law)/i;
const ORDAINING_BLOCK_RE = /^The\s+(?:City\s+)?Council\s+of\s+.+does\s+ordain/i;
const CLAUSE_MARKER_PATTERNS: [string, RegExp][] = [
  ['subd', /^(Subd\.?\s*\d+\.?)\s+(.*)$/i],
  ['paren_roman', /^(\((?:i{1,3}|iv|vi{0,3}|ix|x{1,3})\))\s+(.*)$/],
  ['paren_lower', /^(\([a-z]{1,2}\))\s+(.*)$/],
  ['paren_upper', /^(\([A-Z]{1,2}\))\s+(.*)$/],
  ['paren_num', /^(\(\d{1,3}\))\s+(.*)$/],
  ['num_dot', /^(\d{1,3}\.)\s+(.*)$/],
  ['upper_dot', /^([A-Z]\.)\s+(.*)$/],
  ['lower_dot', /^([a-z]{1,2}\.)\s+(.*)$/],
  ['bullet', /^([•●▪▫◦-])\s+(.*)$/],
];

function matchClauseBlock(block: string) {
  for (const [family, re] of CLAUSE_MARKER_PATTERNS) {
    const m = block.match(re);
    if (m) return { family, marker: m[1], text: m[2] };
  }
  return null;
}

function parseMarkdownTableBlock(block: string): TableBlock | null {
  const lines = String(block || '')
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length < 2) return null;
  if (!lines[0].includes('|') || !/^\|?[\s:-]+\|[\s|:-]*$/.test(lines[1])) {
    return null;
  }
  const splitRow = (line: string) => {
    const trimmed = line.replace(/^\|/, '').replace(/\|$/, '');
    return trimmed.split('|').map((c) => c.trim());
  };
  const headers = splitRow(lines[0]);
  if (!headers.length) return null;
  const rows = lines.slice(2).map((l) => {
    const cells = splitRow(l);
    while (cells.length < headers.length) cells.push('');
    return cells.slice(0, headers.length);
  });
  return { type: 'table', headers, rows };
}

function articleBlock(m: RegExpMatchArray, block: string): ArticleBlock {
  return {
    type: 'article',
    label: `${m[1].toUpperCase()} ${m[2].toUpperCase()}${m[3]?.trim() ? ` — ${toReadableHeading(m[3])}` : ''}`,
    raw: block,
  };
}

function subsectionBlock(m: RegExpMatchArray): SubsectionBlock {
  const num = m[1].trim();
  const heading = m[2].trim();
  const rest = (m[3] || '').trim();
  return {
    type: 'subsection',
    id: slugifyAnchor(num),
    number: num,
    heading,
    readableHeading: toReadableHeading(heading),
    text: rest,
  };
}

/** `i.`, `v.` and the like are roman numerals only when they sit under a lettered list. */
interface Clause { family: string; marker: string; text: string }
interface Nesting { levelStack: string[]; lastLowerMarker: string }

function clauseFamily(cm: Clause, nesting: Nesting) {
  if (cm.family !== 'lower_dot' || !nesting.levelStack.includes('lower_dot')) return cm.family;
  if (/^(?:ii|iii|iv|vi{0,3}|ix|x{1,3})\.$/.test(cm.marker)) return 'roman_dot';
  if (cm.marker === 'i.' && nesting.lastLowerMarker !== 'h.') return 'roman_dot';
  return cm.family;
}

/** How deep a clause sits, remembering the list styles seen since the last heading. */
function clauseLevel(fam: string, nesting: Nesting) {
  if (fam === 'bullet') return Math.min(3, Math.max(1, nesting.levelStack.length));
  const idx = nesting.levelStack.indexOf(fam);
  if (idx !== -1) {
    nesting.levelStack = nesting.levelStack.slice(0, idx + 1);
    return Math.min(3, idx);
  }
  nesting.levelStack.push(fam);
  return Math.min(3, nesting.levelStack.length - 1);
}

function clauseBlock(cm: Clause, nesting: Nesting): ClauseBlock {
  const fam = clauseFamily(cm, nesting);
  if (fam === 'lower_dot') nesting.lastLowerMarker = cm.marker;
  return { type: 'clause', level: clauseLevel(fam, nesting), marker: cm.marker, text: cm.text };
}

function otherBlock(block: string): ImageBlock | TextBlock {
  const imgMatch = block.match(IMAGE_BLOCK_RE);
  const url = imgMatch && sameSiteImageSrc(imgMatch[2]);
  if (url) {
    return {
      type: 'image',
      alt: imgMatch[1].trim(),
      url,
      caption: (imgMatch[3] || '').trim(),
    };
  }
  return { type: 'paragraph', text: block };
}

function resetNesting(nesting: Nesting) {
  nesting.levelStack = [];
  nesting.lastLowerMarker = '';
}

function parseBlock(block: string, nesting: Nesting): CodeBlock {
  const tbl = parseMarkdownTableBlock(block);
  if (tbl) return tbl;
  let m: RegExpMatchArray | null;
  if ((m = block.match(ARTICLE_BLOCK_RE))) {
    resetNesting(nesting);
    return articleBlock(m, block);
  }
  if (HISTORY_BLOCK_RE.test(block)) return { type: 'history', text: block };
  if (ORDAINING_BLOCK_RE.test(block)) return { type: 'ordaining', text: block };
  if ((m = block.match(SUBSECTION_PUNCT_RE)) || (m = block.match(SUBD_HEAD_RE)) || (m = block.match(SUBSECTION_CAPS_RE))) {
    resetNesting(nesting);
    return subsectionBlock(m);
  }
  const cm = matchClauseBlock(block);
  if (cm) return clauseBlock(cm, nesting);
  return otherBlock(block);
}

/**
 * A block whose clauses were typed one to a line, as one block for each. Other lines belong to what
 * is above them, so text that was wrapped, as from a PDF, stays one paragraph.
 */
function splitAtClauses(block: string): string[] {
  if (parseMarkdownTableBlock(block)) return [block];
  const parts: string[][] = [];
  for (const line of block.split(/\r?\n/).map((l) => l.trim())) {
    if (!parts.length || matchClauseBlock(line) || HISTORY_BLOCK_RE.test(line)) parts.push([line]);
    else parts[parts.length - 1].push(line);
  }
  if (parts.length === 1) return [block];
  return parts.map((lines) => lines.join(' '));
}

export function parseStructuredCodeBody(body: string | null | undefined): CodeBlock[] {
  const raw = String(body || '').trim();
  if (!raw) return [];
  const rawBlocks = raw.split(/(?:\r?\n){2,}/).map((b) => b.trim()).filter(Boolean).flatMap(splitAtClauses);
  const nesting: Nesting = { levelStack: [], lastLowerMarker: '' };
  return rawBlocks.map((block) => parseBlock(block, nesting));
}

export function extractSubsectionsForToc(section: { body?: string } | null | undefined): SubsectionEntry[] {
  const blocks = parseStructuredCodeBody(section?.body || '');
  return blocks
    .filter((b): b is SubsectionBlock => b.type === 'subsection')
    .map((b) => ({
      id: b.id,
      number: b.number,
      label: b.readableHeading || b.heading,
    }));
}
