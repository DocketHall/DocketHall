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

import { useEffect, useState } from 'react';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { listOf, useLoaded } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { fillFromContractor, fillFromPermit, preselect, restoreDraft, takeHandoff } from './loadApplication.js';
import { useLateContact } from '../../../core/contactPrefill.js';
import type { Catalog, Me } from '../detailTypes.js';
import type { ApplicationSetters } from './useApplicationFields.js';
import type {
  LinkCandidateOut, MyContractorOut, PermitDetailOut, RegisteredContractorOut, StaffCatalogOut,
} from '../../../core/apiTypes/index.js';

const NO_CATALOG: Catalog = { settings: {}, types: [], uses: [] };

const loadRegistered = (address: string) => fetchAllPages<RegisteredContractorOut>(address, { firstPageBare: true });

/** Fills in the applicant's own details, asked for once. A failure is not told: the blanks can be typed instead. */
function useOwnDetails(wanted: boolean, contractorsOn: boolean, set: ApplicationSetters) {
  const { data: registration } = useApi<MyContractorOut>(wanted && contractorsOn ? '/api/permits/contractors/mine' : null, { once: true });
  const { data: earlier } = useApi<PermitDetailOut[]>(wanted ? '/api/permits/mine' : null, { once: true });
  useEffect(() => {
    if (registration?.contractor) fillFromContractor(registration.contractor, set);
  }, [registration, set]);
  useEffect(() => {
    if (earlier?.[0]) fillFromPermit(earlier[0], set);
  }, [earlier, set]);
}

/** Loads the catalog and fills in whatever is already known about this application. */
export function useLoadApplication({ initialTypeId, initialUseId, me, forSomeoneElse, contractorsOn, set }: {
  initialTypeId?: number | null; initialUseId?: number | null; me?: Me | null; forSomeoneElse: boolean;
  contractorsOn: boolean; set: ApplicationSetters;
}) {
  const [draftId, setDraftId] = useState<number | null>(null);
  // These two fill in the form, so they are asked for once: a later answer would undo what was chosen or typed.
  const draft = useApi<PermitDetailOut>(draftId ? `/api/permits/${draftId}` : null, { once: true });
  const catalog = useApi<StaffCatalogOut>('/api/permits/catalog', { once: true });
  const permits = useApi<LinkCandidateOut[]>('/api/permits/link-candidates');
  const contractors = useLoaded<RegisteredContractorOut[]>('rows', contractorsOn ? '/api/permits/contractors/registered' : null, loadRegistered);
  const loads = [
    { what: 'The application you were continuing', meanwhile: undefined, ...draft },
    { what: 'Permit types', meanwhile: undefined, ...catalog },
    { what: 'Your permits', meanwhile: 'None can be linked until then.', ...permits },
    { what: 'Registered contractors', meanwhile: 'You can also enter the contractor by hand.', ...contractors },
  ];

  useEffect(() => {
    const handed = takeHandoff(set);
    if (handed) setDraftId(handed);
  }, [initialTypeId, initialUseId, forSomeoneElse, contractorsOn, set]);
  useEffect(() => {
    if (catalog.data) preselect(catalog.data, initialTypeId, initialUseId, set);
  }, [catalog.data, initialTypeId, initialUseId, set]);
  useEffect(() => {
    if (draft.data && ['draft', 'needs_info'].includes(draft.data.status)) restoreDraft(draft.data, set);
  }, [draft.data, set]);
  useOwnDetails(!forSomeoneElse, contractorsOn, set);

  useLateContact(forSomeoneElse ? null : me, ({ email }) => set.setApplicantEmail((typed) => typed || email));

  return {
    catalog: catalog.data ?? NO_CATALOG, linkCandidates: listOf(permits.data), registeredContractors: listOf(contractors.data),
    failed: loads.filter((l) => l.error),
  };
}
