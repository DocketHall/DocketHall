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

import { PERMIT_PREFILL_STORAGE_KEY } from '../../../core/api.js';
import type { Catalog, Contractor, PermitDetail } from '../detailTypes.js';
import type { Application } from './application.js';

type InitialId = number | null | undefined;

/** The type and use that a link names. A type with one use chooses that too. */
export function preselected(data: Catalog, typeId: InitialId, useId: InitialId): Partial<Application> {
  const type = typeId && (data.types || []).find((t) => t.id === typeId);
  if (!type) return {};
  const uses = (data.uses || []).filter((u) => u.permit_type_id === type.id);
  const use = (useId && uses.find((u) => u.id === useId)) || (uses.length === 1 && uses[0]);
  return { permit_type_id: String(type.id), ...(use ? { permit_use_id: String(use.id) } : {}) };
}

/** Whom the applicant's own registration or latest application says to contact. */
export const contactOf = ({ contact_name, business_name, email, phone }: Partial<Contractor>) => ({
  applicant_name: (contact_name || business_name || '').trim(), applicant_email: (email || '').trim(), applicant_phone: (phone || '').trim(),
});
export const applicantOf = ({ applicant_name, applicant_email, applicant_phone }: Pick<PermitDetail, 'applicant_name' | 'applicant_email' | 'applicant_phone'>) => ({
  applicant_name: (applicant_name || '').trim(), applicant_email: (applicant_email || '').trim(), applicant_phone: (applicant_phone || '').trim(),
});

const HANDED = ['project_name', 'property_address', 'parcel_id', 'owner_name', 'applicant_name', 'applicant_email', 'applicant_phone'] as const;

/** Take what another page hands over in session storage: details to start with, and the draft to resume. */
export function takeHandoff(): { draftId: number | null; details: Partial<Application> } {
  let draftId: number | null = null;
  let details: Partial<Application> = {};
  try {
    const draftRaw = sessionStorage.getItem('dockethall_permit_draft_id');
    if (draftRaw) {
      sessionStorage.removeItem('dockethall_permit_draft_id');
      draftId = Number(draftRaw);
    }
    const raw = sessionStorage.getItem(PERMIT_PREFILL_STORAGE_KEY);
    if (raw) {
      sessionStorage.removeItem(PERMIT_PREFILL_STORAGE_KEY);
      const handed = JSON.parse(raw) as Partial<Record<(typeof HANDED)[number], string>> & { prerequisite_permit_id?: number };
      details = Object.fromEntries(HANDED.filter((name) => handed[name]).map((name) => [name, handed[name]]));
      if (handed.prerequisite_permit_id) details.prerequisite_permit_id = String(handed.prerequisite_permit_id);
    }
  } catch {} // private browsing or a damaged handoff: the form starts blank
  return { draftId, details };
}
