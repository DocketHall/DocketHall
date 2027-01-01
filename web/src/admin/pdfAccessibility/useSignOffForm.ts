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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { WEB_ONLY_TYPES } from './constants.js';
import { savedText, versionUrl } from './webVersions.js';
import type { AuditItem, Companion } from './types.js';
import type { WebVersionOut } from '../../core/apiTypes/index.js';

interface SignOffOptions {
  item: AuditItem;
  companion: Companion | null;
  /** Another one starts the checks afresh. */
  round: number;
  onApproved: (approved: Companion) => void;
  /** Shows what is stored now. False when it could not be loaded. */
  showNewest: () => Promise<boolean>;
}

/** The person's checks and publishing choice, needed before a version is approved. */
export function useSignOffForm({ item, companion, round, onApproved, showNewest }: SignOffOptions) {
  const showToast = useToast();
  return useAppForm({
    values: {
      numbers_dates_checked: false,
      headings_tables_order_checked: false,
      alt_text_checked: false,
      visual_keyboard_checked: false,
      review_note: '',
      publication: WEB_ONLY_TYPES.includes(item.source_type) ? 'web_only' : 'alongside',
      keep_pdf_reason: '',
      resolved_gaps: [] as string[],
    },
    record: round,
    send: async (values) => {
      if (values.publication === 'web_only' && !(await confirmAction({
        title: `Publish and retire the PDF of "${item.title}"?`,
        message: 'Residents will get the web page and can no longer open the PDF. Staff keep the PDF. To make it public again, use Unpublish.',
        confirmLabel: 'Publish and retire the PDF',
      }))) return NOT_SENT;
      try {
        return await api<WebVersionOut>(`${versionUrl(item)}/approve`, {
          method: 'POST',
          body: JSON.stringify({ ...values, keep_pdf_reason: values.publication === 'alongside' ? values.keep_pdf_reason.trim() : '' }),
          opened: savedText(companion),
        });
      } catch (err) {
        if ((err as ApiError).status !== 409) throw err;
        // The source PDF or the saved version changed: show what is stored now, unapproved
        showToast((err as Error).message, 'error');
        const shown = await showNewest();
        await refresh('/api/pdf/audit');
        if (!shown) throw err;
        return NOT_SENT;
      }
    },
    done: async (approved) => {
      onApproved(approved);
      showToast('Approved and published the web version', 'ok');
      await refresh('/api/pdf/audit');
    },
  });
}

export type SignOffForm = ReturnType<typeof useSignOffForm>;

/** A new text is checked again. How it is published was not about the text, so that choice stays. */
export function checkAgain(form: SignOffForm) {
  const { publication, keep_pdf_reason } = form.getValues();
  form.startOver();
  form.set('publication', publication);
  form.set('keep_pdf_reason', keep_pdf_reason);
}
