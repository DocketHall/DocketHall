/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

// Addresses of the public reservation pages. The server builds the same ones for its emails.

// Letters that Unicode decomposition leaves whole.
const LETTERS: Record<string, string> = { ß: 'ss', æ: 'ae', œ: 'oe', ø: 'o', ł: 'l', đ: 'd', ð: 'd', þ: 'th', ħ: 'h', ŧ: 't', ı: 'i' };

// The same rules as api/app/slugs.py, without the code it adds for other scripts:
// these addresses carry the ID.
export function slugify(text: string | null | undefined) {
  return String(text || '').normalize('NFKD').toLowerCase().normalize('NFKD')
    .replace(/\p{Mn}/gu, '')
    .replace(/[ßæœøłđðþħŧı]/g, (letter) => LETTERS[letter])
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 80).replace(/-+$/, '');
}

const itemSlug = (kind: string, id: number | string, name: string | null | undefined) => [`${kind}-${id}`, slugify(name)].filter(Boolean).join('-');

export const facilitySlug = (facility: { id: number | string; name?: string }) => itemSlug('facility', facility.id, facility.name);
export const programSlug = (program: { id: number | string; title?: string }) => itemSlug('program', program.id, program.title);
export const reservePath = (slug: string) => `/reserve/${slug}`;
