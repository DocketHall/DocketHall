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

import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import { missingError, validationError } from '../../core/http.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { savedText, versionUrl } from './webVersions.js';
import type { Version } from './webVersions.js';
import type { AuditItem, Companion } from './types.js';
import type { WebVersionOut } from '../../core/apiTypes/index.js';

/** The text and language of a web version while they are edited. Saving makes it a draft. */
export function useDraftForm(item: AuditItem, { companion, preview }: Version, onSaved: (saved: Companion) => void) {
  const showToast = useToast();
  return useAppForm({
    values: { language: preview.language || '', html_content: preview.html || '' },
    send: async ({ language, html_content }) => {
      if (!html_content.trim()) throw missingError('html_content');
      if (!language.trim()) throw validationError([{ loc: ['body', 'language'], msg: 'Enter the language of the document, for example en or es.' }]);
      if (companion?.status === 'approved' && !(await confirmAction({
        title: `Replace the published web version of "${item.title}"?`,
        message: 'Saving this replaces the published web version. Residents cannot open it again until the new version is reviewed and approved.',
        confirmLabel: 'Replace with draft',
        danger: true,
      }))) return NOT_SENT;
      return api<WebVersionOut>(versionUrl(item), {
        method: 'PUT',
        body: JSON.stringify({
          title: preview.title || item.title || '',
          language: language.trim(),
          html_content,
          source_sha256: preview.source_sha256 || '',
          source_page_count: preview.page_count || 0,
          generation_method: 'ocr_deterministic',
          used_ocr: Boolean(preview.used_ocr),
        }),
        opened: savedText(companion),
      });
    },
    done: async (saved) => {
      onSaved(saved);
      showToast('Saved the web version as a draft', 'ok');
      await refresh('/api/pdf/audit');
    },
  });
}
