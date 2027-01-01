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

import type { ApiError } from '../../core/api.js';
import { api } from '../../core/api.js';
import { savedPreview } from './previewContent.js';
import type { AuditItem, Companion, HtmlPreview } from './types.js';
import type { ConvertedDocumentOut, WebVersionOut } from '../../core/apiTypes/index.js';

/** What is shown of a stored file: its saved web version, if it has one, and that version or a new conversion. */
export interface Version {
  companion: Companion | null;
  preview: HtmlPreview;
}

export const versionUrl = (item: AuditItem) => `/api/pdf/companions/${item.source_type}/${item.source_id}`;

export async function convertStoredPdf(item: AuditItem): Promise<HtmlPreview> {
  return api<ConvertedDocumentOut>(`/api/pdf/audit/${item.source_type}/${item.source_id}/html`);
}

/** The saved version when there is one, because that is what gets approved and published. */
export async function loadVersion(item: AuditItem): Promise<Version> {
  try {
    const companion = await api<WebVersionOut>(versionUrl(item));
    if (companion?.html_content) return { companion, preview: savedPreview(companion) };
  } catch (err) {
    if ((err as ApiError).status !== 404) throw err;
  }
  return { companion: null, preview: await convertStoredPdf(item) };
}

/** What the server had when the editor was opened, with no text when there was no web version yet. */
export const savedText = (companion: Companion | null) => ({
  html_content: companion?.html_content ?? '', title: companion?.title ?? '', language: companion?.language,
});
