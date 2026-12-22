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

import { checkPdfFileBeforeUpload } from '../../core/a11y.js';

/** Tell staff when a PDF they are uploading fails the accessibility pre-check. */
export async function warnPdf(file, showToast) {
  const res = await Promise.resolve(checkPdfFileBeforeUpload(file)).catch(() => null);
  if (!res || res.compliant) return;
  const scanned = (res.checks || []).some((c) => c.id === 'text' && c.status === 'fail');
  showToast(
    scanned
      ? `Accessibility warning: "${file.name}" has no selectable text layer (scanned PDF).`
      : `Accessibility warning: "${file.name}" scored ${res.score}% (${res.summary}).`,
    'error',
  );
}
