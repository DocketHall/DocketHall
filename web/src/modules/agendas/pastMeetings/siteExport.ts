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

/** The address of a file that an import can take, up to its name. */
const FILE_LINK = /[^"'\s<>]*\/([^"'\s<>/?#]+\.(?:pdf|docx?))(?=["'\s<>?#]|$)/gi;

const said = (item: Element, tag: string) => item.getElementsByTagName(tag)[0]?.textContent?.trim() ?? '';

function plainName(name: string) {
  try {
    return decodeURIComponent(name);
  } catch {
    return name; // a % that stands for itself
  }
}

/**
 * For each file on a WordPress site, the title of the page that links it: "2012 Minutes" for "May-8.pdf".
 *
 * `xml` is what Tools > Export of WordPress writes. A file that several pages link is left out, as they can say
 * different things. One that no page links has the page that it was uploaded to.
 */
export function pagesOfFiles(xml: string): Map<string, string> {
  const doc = new DOMParser().parseFromString(xml, 'text/xml');
  const items = Array.from(doc.getElementsByTagName('item'));
  if (!items.some((item) => said(item, 'wp:post_type'))) {
    throw new Error('This is not an export of a WordPress site. In WordPress, open Tools, Export, and choose All content.');
  }
  const links = new Map<string, Set<string>>();
  const titles = new Map<string, string>();
  for (const item of items) {
    const title = said(item, 'title').replaceAll('/', ' ');
    if (!title || said(item, 'wp:post_type') === 'attachment') continue;
    titles.set(said(item, 'wp:post_id'), title);
    for (const [, name] of said(item, 'content:encoded').matchAll(FILE_LINK)) {
      const file = plainName(name);
      links.set(file, (links.get(file) ?? new Set()).add(title));
    }
  }
  const pages = new Map<string, string>();
  for (const item of items) {
    const file = plainName(said(item, 'wp:attachment_url').split('/').pop() ?? '');
    const title = titles.get(said(item, 'wp:post_parent'));
    if (file && title && !links.has(file)) pages.set(file, title);
  }
  for (const [file, [title, ...others]] of links) if (!others.length) pages.set(file, title);
  return pages;
}
