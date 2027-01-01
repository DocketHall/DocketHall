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

import { NotConfirmed } from '../../../core/http.js';
import { INSPECTOR_DRAFTS_KEY_PREFIX } from '../../../core/api.js';
import { inspectorScope } from '../../../core/fieldWork.js';
import type { ChecklistEntry, Inspection, Me } from '../detailTypes.js';
import type { PermitInspectionOut } from '../../../core/apiTypes/index.js';

export const FIELD_TABS = ['today', 'mine', 'scheduled', 'map', 'completed', 'cancelled'];

/** An inspection as the field queue lists it. */
export type QueuedInspection = PermitInspectionOut;

/** A photo kept on the device until the server has it. */
export interface FieldPhoto {
  id: string;
  scope: string;
  inspectionId: number;
  permitId: number;
  name: string;
  blob: Blob;
  savedAt?: string;
}

/** A visit saved on this device and not yet sent. Older versions kept their photos in it. */
export interface InspectionDraft {
  /** The inspector submitted it. Without this mark it is a draft, which is never sent. */
  finished?: boolean;
  owner_user_id?: number | null;
  permit_id: number;
  result: string;
  saved_at?: string;
  checklist?: ChecklistEntry[];
  notes?: string;
  signed_by?: string;
  signature_data?: string;
  photos?: { name: string; dataUrl: string }[];
  inspectionPatched?: boolean;
  /** What the inspection held when the form was first filled. */
  opened?: OpenedVisit;
}

export type OpenedVisit = Pick<Inspection, 'result' | 'notes' | 'checklist' | 'signed_by'>;

export type Drafts = Record<string, InspectionDraft>;

export function inspectorStorageKeys(me: Me | null | undefined) {
  const scope = inspectorScope(me);
  return {
    scope,
    draftsKey: `${INSPECTOR_DRAFTS_KEY_PREFIX}${scope}`,
    cacheKey: `dockethall_inspector_queue_cache_v2_${scope}`,
    parcelsKey: `dockethall_inspector_parcels_v2_${scope}`,
  };
}

export function readJsonStorage<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

export function writeJsonStorage(key: string, val: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(val));
    return true;
  } catch {
    return false;
  }
}

export function fileToDataUrl(file: Blob) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string); // readAsDataURL gives a string
    reader.onerror = () => reject(new Error('Failed to read photo'));
    reader.readAsDataURL(file);
  });
}

export async function downscaleImageFile(file: Blob, maxDim = 1600, quality = 0.8) {
  const rawUrl = await fileToDataUrl(file);
  if (typeof document === 'undefined' || typeof Image === 'undefined') return rawUrl;
  return new Promise<string>((resolve) => {
    const img = new Image();
    img.onload = () => {
      try {
        const w = img.naturalWidth || img.width;
        const h = img.naturalHeight || img.height;
        if (!w || !h || (w <= maxDim && h <= maxDim && rawUrl.length < 350_000)) {
          resolve(rawUrl);
          return;
        }
        const scale = Math.min(1, maxDim / Math.max(w, h));
        const canvas = document.createElement('canvas');
        canvas.width = Math.max(1, Math.round(w * scale));
        canvas.height = Math.max(1, Math.round(h * scale));
        const ctx = canvas.getContext('2d');
        if (!ctx) {
          resolve(rawUrl);
          return;
        }
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        const compressed = canvas.toDataURL('image/jpeg', quality);
        resolve(compressed && compressed.length < rawUrl.length ? compressed : rawUrl);
      } catch {
        resolve(rawUrl);
      }
    };
    img.onerror = () => resolve(rawUrl);
    img.src = rawUrl;
  });
}

// The API client sets a status on every answer from the server, so an error without one means
// the request never got through. A question that was answered with No has none either.
export const isConnectionError = (err: unknown) => !(err instanceof NotConfirmed) && !(err as { status?: number } | null | undefined)?.status;

export function dataUrlToBlob(dataUrl: string) {
  const [meta, b64] = dataUrl.split(',');
  const mime = (meta.match(/data:([^;]+);/) || [])[1] || 'image/jpeg';
  const bin = atob(b64);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) arr[i] = bin.charCodeAt(i);
  return new Blob([arr], { type: mime });
}

/** The inspection as somebody began to fill the form, which may be days before the visit is sent. */
export function openedVisit(ins: Inspection, draft: InspectionDraft | undefined): OpenedVisit {
  const { result, notes, checklist, signed_by } = ins;
  return draft?.opened ?? { result, notes, checklist, signed_by };
}

/** What the inspection form starts with: the unsynced draft on this device, then the record. */
export function formValues(ins: Inspection, draft: InspectionDraft | undefined, me: Me | null | undefined) {
  const saved: Partial<InspectionDraft> = draft || {};
  const checklist = Array.isArray(ins.checklist) ? ins.checklist.map((c) => ({ ...c })) : [];
  return {
    checklist: saved.checklist || checklist,
    result: saved.result || ins.result || 'scheduled',
    notes: saved.notes ?? ins.notes ?? '',
    signed_by: saved.signed_by ?? ins.signed_by ?? me?.username ?? '',
    signature_data: saved.signature_data ?? ins.signature_data ?? '',
  };
}

export type VisitForm = ReturnType<typeof formValues>;

/** The result plus whatever differs from the inspection as loaded. */
export function draftOf(ins: QueuedInspection, values: VisitForm, { finished, opened, me }: {
  finished: boolean; opened: OpenedVisit; me?: Me | null;
}) {
  const draft: InspectionDraft = {
    owner_user_id: me?.id ?? null,
    permit_id: ins.permit_id,
    finished,
    result: values.result,
    saved_at: new Date().toISOString(),
    opened,
  };
  if (JSON.stringify(values.checklist) !== JSON.stringify(ins.checklist || [])) draft.checklist = values.checklist;
  if (values.notes !== (ins.notes || '')) draft.notes = values.notes;
  if (values.signed_by !== (ins.signed_by || '')) draft.signed_by = values.signed_by;
  if (values.signature_data !== (ins.signature_data || '')) draft.signature_data = values.signature_data;
  return draft;
}
