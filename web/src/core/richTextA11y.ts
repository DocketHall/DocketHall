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

// Accessibility rules shared by the rich text renderer and editor.
import { getLinkTextWarnings } from './a11y.js';
import { DEFAULT_THEME, contrastRatio } from './theme.js';

// CSS named colours as name+rrggbb.
const NAMED = ('aliceblue f0f8ff antiquewhite faebd7 aqua 00ffff aquamarine 7fffd4 azure f0ffff beige f5f5dc bisque ffe4c4 black 000000 '
  + 'blanchedalmond ffebcd blue 0000ff blueviolet 8a2be2 brown a52a2a burlywood deb887 cadetblue 5f9ea0 chartreuse 7fff00 chocolate d2691e '
  + 'coral ff7f50 cornflowerblue 6495ed cornsilk fff8dc crimson dc143c cyan 00ffff darkblue 00008b darkcyan 008b8b darkgoldenrod b8860b '
  + 'darkgray a9a9a9 darkgreen 006400 darkgrey a9a9a9 darkkhaki bdb76b darkmagenta 8b008b darkolivegreen 556b2f darkorange ff8c00 '
  + 'darkorchid 9932cc darkred 8b0000 darksalmon e9967a darkseagreen 8fbc8f darkslateblue 483d8b darkslategray 2f4f4f darkslategrey 2f4f4f '
  + 'darkturquoise 00ced1 darkviolet 9400d3 deeppink ff1493 deepskyblue 00bfff dimgray 696969 dimgrey 696969 dodgerblue 1e90ff '
  + 'firebrick b22222 floralwhite fffaf0 forestgreen 228b22 fuchsia ff00ff gainsboro dcdcdc ghostwhite f8f8ff gold ffd700 goldenrod daa520 '
  + 'gray 808080 green 008000 greenyellow adff2f grey 808080 honeydew f0fff0 hotpink ff69b4 indianred cd5c5c indigo 4b0082 ivory fffff0 '
  + 'khaki f0e68c lavender e6e6fa lavenderblush fff0f5 lawngreen 7cfc00 lemonchiffon fffacd lightblue add8e6 lightcoral f08080 '
  + 'lightcyan e0ffff lightgoldenrodyellow fafad2 lightgray d3d3d3 lightgreen 90ee90 lightgrey d3d3d3 lightpink ffb6c1 lightsalmon ffa07a '
  + 'lightseagreen 20b2aa lightskyblue 87cefa lightslategray 778899 lightslategrey 778899 lightsteelblue b0c4de lightyellow ffffe0 '
  + 'lime 00ff00 limegreen 32cd32 linen faf0e6 magenta ff00ff maroon 800000 mediumaquamarine 66cdaa mediumblue 0000cd mediumorchid ba55d3 '
  + 'mediumpurple 9370db mediumseagreen 3cb371 mediumslateblue 7b68ee mediumspringgreen 00fa9a mediumturquoise 48d1cc '
  + 'mediumvioletred c71585 midnightblue 191970 mintcream f5fffa mistyrose ffe4e1 moccasin ffe4b5 navajowhite ffdead navy 000080 '
  + 'oldlace fdf5e6 olive 808000 olivedrab 6b8e23 orange ffa500 orangered ff4500 orchid da70d6 palegoldenrod eee8aa palegreen 98fb98 '
  + 'paleturquoise afeeee palevioletred db7093 papayawhip ffefd5 peachpuff ffdab9 peru cd853f pink ffc0cb plum dda0dd powderblue b0e0e6 '
  + 'purple 800080 rebeccapurple 663399 red ff0000 rosybrown bc8f8f royalblue 4169e1 saddlebrown 8b4513 salmon fa8072 sandybrown f4a460 '
  + 'seagreen 2e8b57 seashell fff5ee sienna a0522d silver c0c0c0 skyblue 87ceeb slateblue 6a5acd slategray 708090 slategrey 708090 '
  + 'snow fffafa springgreen 00ff7f steelblue 4682b4 tan d2b48c teal 008080 thistle d8bfd8 tomato ff6347 turquoise 40e0d0 violet ee82ee '
  + 'wheat f5deb3 white ffffff whitesmoke f5f5f5 yellow ffff00 yellowgreen 9acd32').split(' ');
const NAMED_HEX = new Map<string, string>();
for (let i = 0; i < NAMED.length; i += 2) NAMED_HEX.set(NAMED[i], `#${NAMED[i + 1]}`);

function toHex(color: unknown) {
  const s = String(color || '').trim().toLowerCase();
  if (/^#[0-9a-f]{6}$/.test(s)) return s;
  if (/^#[0-9a-f]{3}$/.test(s)) return `#${[...s.slice(1)].map((c) => c + c).join('')}`;
  return NAMED_HEX.get(s) || null;
}

/** The background rich text sits on: the card surface, or the tint inside a callout. */
export function surfaceColor(quote = false) {
  const [name, fallback] = quote ? ['--cd-tint', DEFAULT_THEME.theme_tint] : ['--cd-surface', DEFAULT_THEME.theme_surface];
  const set = typeof document === 'undefined' ? '' : document.documentElement.style.getPropertyValue(name);
  return toHex(set) || fallback;
}

/** True when text in this colour reaches 4.5:1 on the background (WCAG 1.4.3). */
export function isReadableColor(color: unknown, background = surfaceColor()) {
  const hex = toHex(color);
  // Both are six-digit colors by now, so there is a ratio.
  return Boolean(hex) && contrastRatio(hex, toHex(background) || '#ffffff')! >= 4.5;
}

export const LANGUAGES = [
  ['es', 'Spanish'], ['en', 'English'], ['fr', 'French'], ['de', 'German'], ['pt', 'Portuguese'], ['it', 'Italian'],
  ['zh', 'Chinese'], ['vi', 'Vietnamese'], ['ko', 'Korean'], ['tl', 'Tagalog'], ['ar', 'Arabic'], ['ru', 'Russian'],
  ['pl', 'Polish'], ['ht', 'Haitian Creole'], ['ja', 'Japanese'], ['hi', 'Hindi'],
];

const ISO_639_1 = new Set(('aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce ch co cr cs cu cv cy da de dv dz '
  + 'ee el en eo es et eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha he hi ho hr ht hu hy hz ia id ie ig ii ik io is it iu ja jv ka '
  + 'kg ki kj kk kl km kn ko kr ks ku kv kw ky la lb lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn no nr '
  + 'nv ny oc oj om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq sr ss st su sv sw ta te tg th ti tk '
  + 'tl tn to tr ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi yo za zh zu').split(' '));

export function isValidLang(code: unknown) {
  const m = /^([a-z]{2})(-[A-Z]{2})?$/.exec(String(code || ''));
  return !!m && ISO_639_1.has(m[1]);
}

const FILLER_ALT = /^(photo|image|picture|embedded article image|city code figure|[^/]*\.(png|jpe?g|gif|webp))?$/i;

/** Everything in rich text that would publish as an accessibility failure. */
export function getRichTextIssues(text: unknown) {
  const raw = String(text || '');
  const issues = new Set<string>();

  for (const m of raw.matchAll(/!\[([^\]]*)\]\(([^)\s]+)\)/g)) {
    if (FILLER_ALT.test(m[1].trim())) issues.add(`Error: an image has no description (${m[2]}). Write what it shows between the square brackets.`);
  }
  for (const m of raw.matchAll(/(^|[^!])\[\s*\]\(([^)\s]+)\)/g)) issues.add(`A link has no label (${m[2]}). Say where it goes.`);
  if (/\[Descriptive Link Text\]\(/i.test(raw)) issues.add('Replace the placeholder "Descriptive Link Text" with a label that says where the link goes.');
  for (const warning of getLinkTextWarnings(raw)) issues.add(warning);

  // A colour span inside a callout sits on the tint, not the card.
  for (const m of raw.matchAll(/\{color:([#a-zA-Z0-9]+)\}/g)) {
    const lineStart = raw.lastIndexOf('\n', m.index) + 1;
    const quote = raw.slice(lineStart).trimStart().startsWith('>');
    if (!isReadableColor(m[1], surfaceColor(quote))) {
      issues.add(`Text colour ${m[1]} is too faint to read (below 4.5:1). Residents will see the normal text colour instead.`);
    }
  }

  let previous = 0;
  for (const line of raw.split('\n')) {
    const m = line.trim().replace(/^(\{(color|lang):[^}]*\})+/, '').match(/^(#{1,6})(\s+|(?<=##)(?=[^\s#]))\S/);
    if (!m) continue;
    const level = m[1].length;
    if (level > (previous || 1) + 1) issues.add(`A heading level is skipped before "${line.trim().replace(/\{[^}]*\}/g, '').replace(/^#+\s*/, '')}". Use the next level down.`);
    previous = level;
  }

  for (const m of raw.matchAll(/\{lang:([^}]*)\}/g)) {
    if (!isValidLang(m[1])) issues.add(`"${m[1]}" is not a recognised language code, so the passage will not be marked.`);
  }
  return [...issues];
}
