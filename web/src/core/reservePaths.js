/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

// Addresses of the public reservation pages. api/app/reserve_links.py builds the same ones.

export function slugify(text) {
  return String(text || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 80).replace(/-+$/, '');
}

const itemSlug = (kind, id, name) => [`${kind}-${id}`, slugify(name)].filter(Boolean).join('-');

export const facilitySlug = (facility) => itemSlug('facility', facility.id, facility.name);
export const programSlug = (program) => itemSlug('program', program.id, program.title);
export const reservePath = (slug) => `/reserve/${slug}`;
