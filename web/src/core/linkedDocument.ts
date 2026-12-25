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

const MAX_TITLE = 240;

/** A path on this site, or '' for anything that could lead elsewhere. */
function sameSitePath(value: string) {
  if (!/^\/(?![/\\])/.test(value)) return '';
  try {
    const url = new URL(value, window.location.origin);
    return url.origin === window.location.origin ? url.pathname + url.search : '';
  } catch {
    return '';
  }
}

/**
 * The document that a link to the accessibility statement is about, from
 * `?document=…&document_url=…&source_type=…&source_id=…`, as props for RequestAccessibleVersionButton.
 * Anyone can write such a link, so it is null unless it gives a title and a path on this site.
 */
export function linkedDocument(search: string | URLSearchParams) {
  const query = new URLSearchParams(search);
  const title = (query.get('document') || '').replace(/[\p{Cc}\p{Cf}]/gu, ' ').replace(/\s+/g, ' ').trim().slice(0, MAX_TITLE);
  const url = sameSitePath(query.get('document_url') || '');
  if (!title || !url) return null;
  const type = query.get('source_type') || '';
  const id = query.get('source_id') || '';
  const known = /^[a-z_]{1,40}$/.test(type) && /^[1-9]\d{0,14}$/.test(id);
  return { documentTitle: title, documentUrl: url, sourceType: known ? type : '', sourceId: known ? Number(id) : null };
}
