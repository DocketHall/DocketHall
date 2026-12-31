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

/** The parsing and publishing options that every import method shares. */
export const DEFAULT_SETTINGS = {
  /** The id of a chapter, or blank to find the chapters in the PDFs. */
  target_chapter_id: '',
  overwrite_existing: false,
  split_children: true,
  enable_ocr: true,
  publish_immediately: false,
  failing_pdfs_reason: '',
};
export type ImportSettings = typeof DEFAULT_SETTINGS;

/** The settings that say how sections are saved, for a request that sends no files. */
export const saveSettings = ({ target_chapter_id, overwrite_existing, publish_immediately }: ImportSettings) => ({
  target_chapter_id: target_chapter_id ? Number(target_chapter_id) : null,
  overwrite_existing,
  publish_immediately,
});

export function uploadForm(settings: ImportSettings, files: File[], commit: boolean) {
  const fd = new FormData();
  for (const f of files) fd.append('files', f);
  fd.append('commit', String(commit));
  fd.append('overwrite_existing', String(settings.overwrite_existing));
  fd.append('split_children', String(settings.split_children));
  fd.append('enable_ocr', String(settings.enable_ocr));
  fd.append('publish_immediately', String(settings.publish_immediately));
  if (settings.target_chapter_id) fd.append('target_chapter_id', settings.target_chapter_id);
  if (settings.failing_pdfs_reason.trim()) fd.append('failing_pdfs_reason', settings.failing_pdfs_reason.trim());
  return fd;
}
