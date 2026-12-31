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


import { useEffect, useMemo, useState } from 'react';
import { useEditAddress } from '../../../core/useEditAddress.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { listOf, together, useLoaded } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import type { CustomField, PermitDetail } from '../detailTypes.js';
import type {
  AiStateOut,
  AssignableStaffOut,
  CatalogOut,
  ContractorCheckOut,
  LinkCandidateOut,
  PaymentConfigOut,
  PermitReviewOut,
  RegisteredContractorOut,
} from '../../../core/apiTypes/index.js';

export type CheckType = 'completeness' | 'code_check';

export type AiReview = PermitReviewOut;

export type AiState = AiStateOut;

const AI_OFF: AiState = { enabled: false, configured: false, checks: { completeness: true, code_check: true }, reviews: [], up_to_date: { completeness: false, code_check: false } };

const NO_FIELDS: CustomField[] = [];

/** The AI reviews of the permit, for managers. An extra: without an answer it stays hidden. */
function useAiState(permit: PermitDetail, isManager: boolean | undefined) {
  const { data, error, change } = useApi<AiStateOut>(isManager ? `/api/ai/permits/${permit.id}/reviews` : null);
  const [aiError, setAiError] = useState('');
  useEffect(() => setAiError(''), [permit]);
  return {
    aiState: data && !error ? { ...AI_OFF, ...data } : AI_OFF, aiError, setAiError,
    setAiState: (next: (now: AiState) => AiState) => change((now) => next({ ...AI_OFF, ...now })),
  };
}

/** The linked contractor's standing. It only adds a badge, so a failure is not told: the license itself is still shown. */
function useContractorCheck(permit: PermitDetail, contractorsOn: boolean) {
  const license = (permit.contractor_license || '').trim();
  const asked = permit.contractor_id
    ? `contractor_id=${encodeURIComponent(permit.contractor_id)}`
    : (license && `license=${encodeURIComponent(license)}`);
  return useApi<ContractorCheckOut>(asked && contractorsOn ? `/api/permits/contractors/check?${asked}` : null).data ?? null;
}

const loadRegistered = (address: string) => fetchAllPages<RegisteredContractorOut>(address, { firstPageBare: true });

/** How an applicant pays. Staff only need to know whether paying online is on. */
function waysToPay(isManager: boolean | undefined, settings: CatalogOut['settings'] | undefined, config: PaymentConfigOut | undefined) {
  const paymentsEnabled = Boolean(config?.enabled);
  if (isManager) return { paymentsEnabled, externalPayUrl: '', payInstructions: '' };
  return {
    paymentsEnabled,
    externalPayUrl: settings?.payment_url || config?.external_payment_url || '',
    payInstructions: (settings?.payment_instructions || '').trim(),
  };
}

/** What the choices and the ways to pay are made from. What failed is named above the permit, with one retry. */
function useLookups(permit: PermitDetail, isManager: boolean | undefined, contractorsOn: boolean) {
  const staff = useApi<AssignableStaffOut[]>(isManager ? '/api/permits/staff-users' : null);
  const registered = useLoaded<RegisteredContractorOut[]>('rows', isManager && contractorsOn ? '/api/permits/contractors/registered' : null, loadRegistered);
  const catalog = useApi<CatalogOut>('/api/permits/public/catalog');
  const linkable = useApi<LinkCandidateOut[]>('/api/permits/link-candidates');
  const config = useApi<PaymentConfigOut>('/api/payments/config');

  const linkCandidates = useMemo(() => listOf(linkable.data).filter((r) => r.id !== permit.id), [linkable.data, permit.id]);
  return {
    staffUsers: listOf(staff.data),
    registeredContractors: listOf(registered.data),
    customFieldDefs: catalog.data?.types?.find((x) => x.id === permit.permit_type_id)?.custom_fields ?? NO_FIELDS,
    linkCandidates,
    ...waysToPay(isManager, catalog.data?.settings, config.data),
    lookupFailures: [
      staff.error && 'the staff list',
      registered.error && 'registered contractors',
      catalog.error && !isManager && 'the payment link',
      config.error && 'payment options',
      catalog.error && 'the extra application fields',
      linkable.error && 'permits that can be linked',
    ].filter(Boolean),
    retryLookups: together(staff, registered, catalog, config, linkable).reload,
  };
}

/** Everything the workspace loads beside the permit itself. */
export function usePermitData({ permit, isManager, contractorsOn }: {
  permit: PermitDetail; isManager?: boolean; contractorsOn: boolean;
}) {
  const ai = useAiState(permit, isManager);
  const [editingDetails, setEditingDetails] = useState(false);
  useEffect(() => {
    setEditingDetails(false);
  }, [permit.id]);
  // Back hides the form and keeps what was typed in it, as moving between the tabs does.
  useEditAddress('details', {
    rows: isManager ? [permit] : [], editingId: editingDetails ? permit.id : null,
    open: () => setEditingDetails(true), close: () => setEditingDetails(false),
  });
  const contractorCheck = useContractorCheck(permit, contractorsOn);
  const lookups = useLookups(permit, isManager, contractorsOn);
  return { ...ai, ...lookups, contractorCheck, editingDetails, setEditingDetails };
}
