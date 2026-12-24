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


import { useRecordForm } from '../../../core/recordForm.js';

function applicantValues(permit) {
  return {
    applicant_name: permit.applicant_name || '',
    applicant_email: permit.applicant_email || '',
    applicant_phone: permit.applicant_phone || '',
    property_address: permit.property_address || '',
    building_name: permit.building_name || '',
    suite_name: permit.suite_name || '',
    parcel_id: permit.parcel_id || '',
    owner_name: permit.owner_name || '',
  };
}

function projectValues(permit) {
  return {
    contractor_id: permit.contractor_id ? String(permit.contractor_id) : '',
    contractor_name: permit.contractor_name || '',
    contractor_license: permit.contractor_license || '',
    estimated_value: permit.estimated_value || '',
    project_description: permit.project_description || '',
    project_name: permit.project_name || '',
  };
}

/**
 * The editable copies of a permit: its review, watchers, applicant details and supplemental answers.
 * They are kept while the workspace moves between its tabs, whose addresses are under `within`.
 */
export function usePermitForms(permit, within) {
  const kept = { within };
  const review = useRecordForm(permit.id, {
    status: permit.status,
    fee_amount: permit.fee_amount || '',
    payment_status: permit.payment_status || 'unpaid',
    expires_at: permit.expires_at || '',
    assessment_final_date: permit.assessment_final_date || '',
    review_notes: permit.review_notes || '',
  }, kept);
  const watchers = useRecordForm(permit.id, { ids: (permit.watchers || []).map((w) => w.user_id) }, kept);
  const detailsForm = useRecordForm(permit.id, { ...applicantValues(permit), ...projectValues(permit) }, kept);
  const customForm = useRecordForm(permit.id, permit.custom_data || {}, kept);
  return { review, watchers, detailsForm, customForm };
}
