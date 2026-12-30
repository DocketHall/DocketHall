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

import { checkPdfFileBeforeUpload } from './a11y.js';
import type { ShowToast } from './toast.jsx';
import { isOfficeFile } from './fileProblems.js';

/** The warning for a Word, Excel or PowerPoint file that failed the pre-check, in the words of the check. '' when it passed. */
export function officeWarning(file: { name: string }, check: { problems?: string[] } | null) {
  if (!isOfficeFile(file.name) || !check?.problems?.length) return '';
  return `Accessibility warning for "${file.name}": ${check.problems.join(' ')}`;
}

/** Tell staff when a file they are uploading fails the accessibility pre-check. */

export async function warnPdf(file: File, showToast: ShowToast) {
  const res = await Promise.resolve(checkPdfFileBeforeUpload(file)).catch(() => null);
  if (!res || res.compliant) return;
  if (isOfficeFile(file.name)) {
    const warning = officeWarning(file, res);
    if (warning) showToast(warning, 'warning');
    return;
  }
  const scanned = (res.checks || []).some((c: { id?: string; status?: string }) => c.id === 'text' && c.status === 'fail');
  showToast(
    scanned
      ? `Accessibility warning: "${file.name}" has no selectable text layer (scanned PDF).`
      : `Accessibility warning: "${file.name}" scored ${res.score}% (${res.summary}).`,
    'warning',
  );
}

/**
 * The same warning from the check the server ran while it stored the file (`upload_check` in its answer), so that a
 * large file is not sent a second time. A file accepted for a stated reason was already discussed.
 */
export function warnUploadCheck(
  check: { compliant?: boolean; reason?: string } | null | undefined, file: { name: string }, showToast: ShowToast,
) {
  if (!check || check.compliant || check.reason === 'admin_override') return;
  if (check.reason === 'needs_fix_before_publish') {
    showToast(
      `"${file.name}" was saved to this draft, but did not pass the automatic accessibility checks. Fix it or publish an accessible web version before publishing the agenda.`,
      'warning',
    );
    return;
  }
  if (check.reason) return;
  showToast(
    `"${file.name}" was uploaded, but did not pass the automatic accessibility checks. Some residents may not be able to read it. Use Check PDF to see why.`,
    'warning',
  );
}
