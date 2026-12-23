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

/**
 * @typedef {object} RecordForm
 * @property {string} doc_number
 * @property {string} category
 * @property {string} title
 * @property {string} counterparty
 * @property {string} effective_date
 * @property {string} expiration_date
 * @property {number|string} renewal_notice_days The number input holds text while it is edited.
 * @property {string} status
 * @property {string} tags
 * @property {string} notes
 * @property {boolean} is_public
 * @property {boolean} auto_unpublish_on_expire
 */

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

export const STATUSES = ['active', 'pending', 'expired', 'archived', 'superseded'];

/** @type {RecordForm} */
export const EMPTY_FORM = {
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

export const recordToForm = (rec) => ({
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

export const renewalDays = (value) => (value === '' ? 30 : Number(value));
