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

export const ADVANCED_SECTIONS = new Set([
  'preferences-agenda',
  'field-inspector',
  'properties',
  'permits-reports',
  'preferences-permits',
  'complaints-manage/assets',
  'preferences-complaints',
  'preferences-calendar',
  'license-fees',
  'compliance-programs',
  'renewals',
  'utilities-manage/delinquency',
  'utilities-manage/rates',
  'citations-manage/tools',
  'citations-manage/reconciliation',
  'directory-manage/boards',
  'integrations',
  'pdf-accessibility',
  'sla-rules',
  'audit',
]);

// Pages that exist only for one module switch. Pages with tabs drop the tab themselves.
/** @type {Array<[RegExp, string, string]>} [path, module, feature] */
export const FEATURE_PAGES = [
  [/^council$/, 'agendas', 'council_submissions'],
  [/^permits-reports$/, 'permits', 'reports'],
  [/^properties$/, 'permits', 'property_360'],
  [/^contractors(\/|$)/, 'licensing', 'contractors'],
  [/^my-account\/contractor$/, 'licensing', 'contractors'],
  [/^compliance-programs(\/|$)/, 'licensing', 'compliance_programs'],
  [/^records-repo\/foia$/, 'records', 'foia_requests'],
  [/^complaints-manage\/work_orders$/, 'complaints', 'work_orders'],
  [/^blog-(manage|admin)(\/|$)/, 'communications', 'blog'],
];

// Matches validate_password_strength() in the API, which asks more of staff accounts.
export const PRIVILEGED_ROLES = new Set(['admin', 'admin_staff', 'non_admin_staff', 'council_member']);
