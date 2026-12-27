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

import { createContext } from 'react';
import type { EditingFoia, FoiaRequest, RepositoryRecord } from './types.js';

export interface RecordForm {
  doc_number: string;
  category: string;
  title: string;
  counterparty: string;
  effective_date: string;
  expiration_date: string;
  /** The number input holds text while it is edited. */
  renewal_notice_days: number | string;
  status: string;
  tags: string;
  notes: string;
  is_public: boolean;
  auto_unpublish_on_expire: boolean;
}

export const PAGE_SIZE = 200;

export const RECORDS_TABS = ['repository', 'foia', 'add', 'notifications'];

export const RECORDS_NOTIFICATION_EVENTS = [
  {
    key: 'records_foia',
    label: 'New FOIA / Public Records Request',
    description: 'Sent to configured staff recipients when a resident submits a public records request online.',
  },
];

export const CATEGORIES = [
  'Contract',
  'Resolution',
  'Ordinance',
  'Agreement',
  'Easement',
  'Policy',
  'Other',
];

/** The usual categories, then any others that records already have, such as imported ones. */
export const withCategories = (used: string[]) => [...CATEGORIES, ...used.filter((c) => c && !CATEGORIES.includes(c))];

export const CategoriesContext = createContext<string[]>(CATEGORIES);

/** What the dialog for a records request opens with. */
export const requestToEdit = (fr: FoiaRequest): EditingFoia => ({
  id: fr.id,
  request_number: fr.request_number,
  assigned_to: fr.assigned_to || '',
  due_date: fr.due_date || '',
  fee_estimate: fr.fee_estimate || '',
  response_notes: fr.response_notes || '',
});

export const STATUSES = ['active', 'pending', 'expired', 'archived', 'superseded'];

export const EMPTY_FORM: RecordForm = {
  doc_number: '',
  category: 'Contract',
  title: '',
  counterparty: '',
  effective_date: '',
  expiration_date: '',
  renewal_notice_days: 30,
  status: 'active',
  tags: '',
  notes: '',
  is_public: false,
  auto_unpublish_on_expire: false,
};

export const recordToForm = (rec: RepositoryRecord): RecordForm => ({
  doc_number: rec.doc_number || '',
  category: rec.category || 'Contract',
  title: rec.title || '',
  counterparty: rec.counterparty || '',
  effective_date: rec.effective_date || '',
  expiration_date: rec.expiration_date || '',
  renewal_notice_days: rec.renewal_notice_days ?? 30,
  status: rec.status || 'active',
  tags: rec.tags || '',
  notes: rec.notes || '',
  is_public: Boolean(rec.is_public),
  auto_unpublish_on_expire: Boolean(rec.auto_unpublish_on_expire),
});

export const renewalDays = (value: number | string) => (value === '' ? 30 : Number(value));

/** Asked before a record with nothing to read is published, as subscribers are emailed then. */
export const PUBLISH_WITHOUT_FILE = {
  message: 'This record has no file attached. Publishing it now emails people who follow public records, with nothing for them to read. '
    + 'To attach a file first, save it without publishing, add the file, then publish.',
  confirmLabel: 'Publish without a file',
};
