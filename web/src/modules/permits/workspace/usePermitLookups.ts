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


import { useMemo } from 'react';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { listOf, together, useLoaded } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { questionsFor } from '../customAnswers.js';
import type { PermitDetail } from '../detailTypes.js';
import type {
  AssignableStaffOut,
  CatalogOut,
  LinkCandidateOut,
  PaymentConfigOut,
  RegisteredContractorOut,
} from '../../../core/apiTypes/index.js';

const NO_NAMES: string[] = [];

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
export function usePermitLookups(permit: PermitDetail, isManager: boolean | undefined, contractorsOn: boolean) {
  const staff = useApi<AssignableStaffOut[]>(isManager ? '/api/permits/staff-users' : null);
  const registered = useLoaded<RegisteredContractorOut[]>('rows', isManager && contractorsOn ? '/api/permits/contractors/registered' : null, loadRegistered);
  const catalog = useApi<CatalogOut>('/api/permits/public/catalog');
  const linkable = useApi<LinkCandidateOut[]>('/api/permits/link-candidates');
  const config = useApi<PaymentConfigOut>('/api/payments/config');

  const linkCandidates = useMemo(() => listOf(linkable.data).filter((r) => r.id !== permit.id), [linkable.data, permit.id]);
  const customFieldDefs = useMemo(() => questionsFor(
    catalog.data?.types?.find((x) => x.id === permit.permit_type_id), catalog.data?.uses?.find((x) => x.id === permit.permit_use_id),
  ), [catalog.data, permit.permit_type_id, permit.permit_use_id]);
  return {
    staffUsers: listOf(staff.data),
    registeredContractors: listOf(registered.data),
    customFieldDefs,
    linkCandidates,
    outsideAgencies: catalog.data?.settings?.outside_agencies ?? NO_NAMES,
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
