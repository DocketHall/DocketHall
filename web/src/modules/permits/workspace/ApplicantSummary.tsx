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


import { useFeature } from '../../../core/features.js';
import { inWords } from '../../../core/words.js';
import { moneyText } from '../../../core/money.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Tag from '../../../core/Tag.jsx';
import { useState } from 'react';
import { api, formatDate } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import UnregisteredContractor from './UnregisteredContractor.jsx';
import { NOT_ISSUED_STATUSES, REVOCABLE_STATUSES, UNDECIDED_STATUSES } from '../statuses.js';
import type { ContractorCheck, PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

interface Filed {
  permit: PermitDetail;
  isManager?: boolean;
  contractorCheck?: ContractorCheck | null;
  onUpdated?: (permit: PermitDetail) => void;
}

function ParcelLine({ permit, isManager, onUpdated }: Omit<Filed, 'contractorCheck'>) {
  const showToast = useToast();
  const [confirmingParcel, setConfirmingParcel] = useState(false);
  const confirmParcel = async () => {
    setConfirmingParcel(true);
    try {
      onUpdated?.(await api<PermitDetailOut>(`/api/permits/${permit.id}`, { method: 'PATCH', body: JSON.stringify({ parcel_verified: true }) }));
      showToast('Property confirmed', 'ok');
    } catch (err) {
      showToast((err as Error).message || 'The property could not be confirmed', 'error');
    } finally {
      setConfirmingParcel(false);
    }
  };
  return (
    <div>
      <strong>Parcel / Owner:</strong> {permit.parcel_id || '—'} / {permit.owner_name || '—'}
      {isManager && [...UNDECIDED_STATUSES, ...REVOCABLE_STATUSES, 'closed'].includes(permit.status) && !permit.parcel_verified && (
        <div>
          <span className="muted">Property not confirmed: the applicant cannot see its survey records.</span>{' '}
          <BusyButton className="btn sm" busy={confirmingParcel} onClick={confirmParcel}>
            {confirmingParcel ? 'Confirming…' : 'Confirm Property'}
          </BusyButton>
        </div>
      )}
      {isManager && (permit.parcel_id || permit.property_address) && (
        <a
          href={`/app/properties?parcel=${encodeURIComponent(permit.parcel_id || '')}&address=${encodeURIComponent(permit.property_address || '')}`}
          className="aside-link"
        >
          Property &amp; Parcel Profile &rarr;
        </a>
      )}
    </div>
  );
}

const STANDING_TONES = { registered: 'ok', pending: 'warn', not_registered: 'neutral' } as const;

function ContractorLine({ permit, isManager, contractorCheck, onUpdated }: Filed) {
  const contractorsOn = useFeature('permits', 'contractors');
  return (
    <div>
      <strong>Contractor:</strong>{' '}
      {permit.contractor_standing === 'owner'
        ? inWords('contractor_standing', 'owner')
        : <>{permit.contractor_name || '—'} (Lic: {permit.contractor_license || '—'})</>}
      {contractorsOn && permit.contractor_standing && permit.contractor_standing !== 'owner' && (
        <Tag tone={STANDING_TONES[permit.contractor_standing]} className="gap-left">{inWords('contractor_standing', permit.contractor_standing)}</Tag>
      )}
      {contractorsOn && isManager && permit.contractor_standing === 'not_registered' && NOT_ISSUED_STATUSES.includes(permit.status)
        && <UnregisteredContractor permit={permit} onUpdated={onUpdated} />}
      {contractorCheck?.matched && <ContractorStanding check={contractorCheck} isManager={isManager} />}
    </div>
  );
}

/** Only staff who manage permits can open the certificate, so no one else is offered a link to it. */
function CertificateBadge({ contractor, isManager }: { contractor: NonNullable<ContractorCheck['contractor']>; isManager?: boolean }) {
  if (!isManager) return <Tag tone="info" className="gap-left">COI on File</Tag>;
  return (
    <a
      className="gap-left"
      href={`/api/permits/contractors/${contractor.id}/coi/download`}
      target="_blank"
      rel="noreferrer"
      title="View Certificate of Insurance linked from contractor registration"
    >
      <Tag tone="info">COI on File ({contractor.coi_filename || 'View'})</Tag>
    <span className="sr-only"> (opens in new tab)</span></a>
  );
}

/** Compliant only means that nothing recorded has lapsed, so insurance is claimed only when some is recorded. */
function standingLabel(check: ContractorCheck) {
  if (!check.compliant) return `Compliance Blocked: ${check.issues.join('; ')}`;
  return check.contractor?.insured ? 'Licensed & Insured' : 'Licensed';
}

function ContractorStanding({ check: contractorCheck, isManager }: { check: ContractorCheck; isManager?: boolean }) {
  return (
    <>
      <Tag
        tone={contractorCheck.compliant ? 'ok' : 'danger'}
        className="gap-left"
        title={contractorCheck.issues?.join('; ') || 'Compliant'}
      >
        {standingLabel(contractorCheck)}
      </Tag>
      {contractorCheck.contractor?.coi_on_file && <CertificateBadge contractor={contractorCheck.contractor} isManager={isManager} />}
      {isManager && (
        <a
          href="/app/contractors"
          className="aside-link"
        >
          View Registration &rarr;
        </a>
      )}
    </>
  );
}

function PropertyLines({ permit, isManager, contractorCheck, onUpdated }: Filed) {
  return (
    <>
      <ParcelLine permit={permit} isManager={isManager} onUpdated={onUpdated} />
      <ContractorLine permit={permit} isManager={isManager} contractorCheck={contractorCheck} onUpdated={onUpdated} />
      <div><strong>Est. Value:</strong> {moneyText(permit.estimated_value) || '—'}</div>
    </>
  );
}

/** The application as filed, for reading. */
export default function ApplicantSummary(props: Filed) {
  const { permit } = props;
  return (
    <>
      <div className="stack-sm small-text">
        {permit.project_name && <div><strong>Project:</strong> {permit.project_name}</div>}
        <div><strong>Applicant:</strong> {permit.applicant_name}{permit.entered_by ? '' : ` (${permit.applicant_username || '—'})`}</div>
        {permit.entered_by && <div><strong>Entered by:</strong> {permit.entered_by}</div>}
        <div><strong>Contact:</strong> {permit.applicant_email || '—'} · {permit.applicant_phone || '—'}</div>
        <div><strong>{permit.permit_kind === 'annual_license' ? 'Location:' : 'Location:'}</strong> {permit.property_address || '—'}</div>
        {(permit.building_name || permit.suite_name) && (
          <div>
            <strong>{permit.permit_kind === 'annual_license' ? 'Beach / Rack / Tag:' : 'Building / Unit:'}</strong>{' '}
            {permit.building_name || '—'} / {permit.suite_name || '—'}
          </div>
        )}
        {permit.permit_kind !== 'annual_license' && <PropertyLines {...props} />}
        <div><strong>Submitted:</strong> {permit.submitted_at ? formatDate(permit.submitted_at) : 'Not submitted yet'}</div>
        {permit.issued_at && <div><strong>Issued:</strong> {formatDate(permit.issued_at)}</div>}
        {permit.closed_at && <div><strong>Closed:</strong> {formatDate(permit.closed_at)}</div>}
      </div>
      {permit.project_description && (
        <div className="gap-above-sm">
          <strong>{permit.permit_kind === 'annual_license' ? 'Vessel / Item Details:' : 'Project Description:'}</strong>
          <p className="muted flush">{permit.project_description}</p>
        </div>
      )}
    </>
  );
}
