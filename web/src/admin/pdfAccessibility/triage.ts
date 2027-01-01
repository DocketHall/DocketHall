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
import { TRIAGE_LABELS } from './constants.js';
import type { AuditItem, Exemption } from './types.js';
import type { ShowToast } from '../../core/toast.jsx';

export const keyOf = (item: AuditItem) => `${item.source_type}:${item.source_id}`;

export async function putTriage(item: AuditItem, body: { triage_status: string; exempt_reason: string } & Partial<Exemption>) {
  await api(`/api/pdf/triage/${item.source_type}/${item.source_id}`, { method: 'PUT', body: JSON.stringify(body) });
}

export const sayTriaged = (showToast: ShowToast, item: AuditItem, status: string) => showToast(`"${item.title}" is now: ${TRIAGE_LABELS[status]}`, 'ok');
