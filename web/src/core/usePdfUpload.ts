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

import { useCallback } from 'react';
import { api } from './api.js';
import { useConfirmDialog } from './ConfirmDialog.jsx';
import type { ApiError } from './api.js';
import type { UserPayload } from './types.js';

// The refusals an administrator may override: a PDF, or a Word, Excel or PowerPoint file, that fails the checks.
const POLICY_BLOCK = /accessibility (policy|checks)|\boverride\b/i;
const MIN_REASON = 5;

/**
 * Upload a file, offering administrators the audited override when the city's PDF
 * accessibility policy refuses it. Render `overrideDialog` once in the page.
 */
export function usePdfUpload(me: Pick<UserPayload, 'role'> | null | undefined) {
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const canOverride = me?.role === 'admin';

  const uploadFile = useCallback(async (url: string, file: File, fields: Record<string, string | Blob> = {}) => {
    const send = (extra: Record<string, string>) => {
      const fd = new FormData();
      fd.append('file', file);
      for (const [k, v] of Object.entries({ ...fields, ...extra })) fd.append(k, v);
      return api(url, { method: 'POST', body: fd });
    };
    try {
      return await send({});
    } catch (caught) {
      const err = caught as ApiError;  // what api() throws
      if (err?.status !== 422 || !POLICY_BLOCK.test(err.message)) throw err;
      if (!canOverride) throw err;
      const reason = await askConfirm({
        title: 'This file is hard for some residents to read',
        message: `${file.name}: ${err.message}`,
        promptLabel: `Reason for publishing it anyway (at least ${MIN_REASON} characters, kept in the audit log)`,
        confirmLabel: 'Publish anyway',
        danger: true,
      });
      if (reason === null || reason.trim().length < MIN_REASON) throw err;
      return send({ override_reason: reason.trim() });
    }
  }, [askConfirm, canOverride]);

  return { uploadFile, overrideDialog: confirmDialog };
}
