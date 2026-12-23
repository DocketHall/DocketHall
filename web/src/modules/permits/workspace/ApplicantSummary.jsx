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


import React from 'react';
import { formatDate } from '../../../core/api.js';

function ParcelLine({ permit, isManager, confirmingParcel, confirmParcel }) {
  return (
    <div>
      <strong>Parcel / Owner:</strong> {permit.parcel_id || '—'} / {permit.owner_name || '—'}
      {isManager && ['approved', 'issued', 'closed'].includes(permit.status) && !permit.parcel_verified && (
        <div>
          <span className="muted">Property not confirmed: the applicant cannot see its survey records.</span>{' '}
          <button
            type="button"
            className="btn sm"
            disabled={confirmingParcel}
            onClick={confirmParcel}
          >
            {confirmingParcel ? 'Confirming…' : 'Confirm Property'}
          </button>
        </div>
      )}
      {isManager && (permit.parcel_id || permit.property_address) && (
        <a
          href={`/app/properties?parcel=${encodeURIComponent(permit.parcel_id || '')}&address=${encodeURIComponent(permit.property_address || '')}`}
          style={{ marginLeft: '.5rem', fontSize: '.82rem' }}
        >
          Property &amp; Parcel Profile &rarr;
        </a>
      )}
    </div>
  );
}

function ContractorLine({ permit, isManager, contractorCheck }) {
  return (
    <div>
      <strong>Contractor:</strong> {permit.contractor_name || '—'} (Lic: {permit.contractor_license || '—'})
      {contractorCheck?.matched && <ContractorStanding check={contractorCheck} isManager={isManager} />}
    </div>
  );
}

function ContractorStanding({ check: contractorCheck, isManager }) {
  return (
    <>
      <span
        className={`badge ${contractorCheck.compliant ? 'active' : 'disabled'}`}
        style={{ marginLeft: '.45rem' }}
        title={contractorCheck.issues?.join('; ') || 'Compliant'}
      >
        {contractorCheck.compliant ? 'Licensed & Insured' : `Compliance Blocked: ${contractorCheck.issues.join('; ')}`}
      </span>
      {contractorCheck.contractor?.coi_on_file && (
        <a
          className="badge"
          style={{ marginLeft: '.35rem', background: '#eff6ff', color: '#1d4ed8', textDecoration: 'none' }}
          href={`/api/permits/contractors/${contractorCheck.contractor.id}/coi/download`}
          target="_blank"
          rel="noreferrer"
          title="View Certificate of Insurance linked from contractor registration"
        >
          COI on File ({contractorCheck.contractor.coi_filename || 'View'})
        <span className="sr-only"> (opens in new tab)</span></a>
      )}
      {isManager && (
        <a
          href="/app/contractors"
          style={{ marginLeft: '.45rem', fontSize: '.82rem' }}
        >
          View Registration &rarr;
        </a>
      )}
    </>
  );
}

function PropertyLines({ permit, isManager, contractorCheck, confirmingParcel, confirmParcel }) {
  return (
    <>
      <ParcelLine permit={permit} isManager={isManager} confirmingParcel={confirmingParcel} confirmParcel={confirmParcel} />
      <ContractorLine permit={permit} isManager={isManager} contractorCheck={contractorCheck} />
      <div><strong>Est. Value:</strong> {permit.estimated_value || '—'}</div>
    </>
  );
}

/** The application as filed, for reading. */
export default function ApplicantSummary(props) {
  const { permit } = props;
  return (
    <>
      <div style={{ fontSize: '.9rem', lineHeight: 1.55 }}>
        {permit.project_name && <div><strong>Project:</strong> {permit.project_name}</div>}
        <div><strong>Applicant:</strong> {permit.applicant_name} ({permit.applicant_username || '—'})</div>
        <div><strong>Contact:</strong> {permit.applicant_email || '—'} · {permit.applicant_phone || '—'}</div>
        <div><strong>{permit.permit_kind === 'annual_license' ? 'Location:' : 'Location:'}</strong> {permit.property_address || '—'}</div>
        {(permit.building_name || permit.suite_name) && (
          <div>
            <strong>{permit.permit_kind === 'annual_license' ? 'Beach / Rack / Tag:' : 'Building / Unit:'}</strong>{' '}
            {permit.building_name || '—'} / {permit.suite_name || '—'}
          </div>
        )}
        {permit.permit_kind !== 'annual_license' && <PropertyLines {...props} />}
        <div><strong>Submitted:</strong> {formatDate(permit.created_at)}</div>
        {permit.issued_at && <div><strong>Issued:</strong> {formatDate(permit.issued_at)}</div>}
        {permit.closed_at && <div><strong>Closed:</strong> {formatDate(permit.closed_at)}</div>}
      </div>
      {permit.project_description && (
        <div style={{ marginTop: '.65rem' }}>
          <strong>{permit.permit_kind === 'annual_license' ? 'Vessel / Item Details:' : 'Project Description:'}</strong>
          <p className="muted" style={{ margin: '.25rem 0 0' }}>{permit.project_description}</p>
        </div>
      )}
    </>
  );
}
