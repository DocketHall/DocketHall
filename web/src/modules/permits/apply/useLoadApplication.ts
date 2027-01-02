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

import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { listOf, useLoaded } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { applicantOf, contactOf, preselected, takeHandoff } from './loadApplication.js';
import { useLateContact } from '../../../core/contactPrefill.js';
import { addressText } from '../../../core/savedAddresses.js';
import { answersOf, BLANK, draftOf } from './application.js';
import type { Application, ApplicationForm, Draft } from './application.js';
import type { Catalog, Me } from '../detailTypes.js';
import type {
  LinkCandidateOut, MyContractorOut, PermitDetailOut, PermitSummaryOut, RegisteredContractorOut, StaffCatalogOut,
} from '../../../core/apiTypes/index.js';

const NO_CATALOG: Catalog = { settings: {}, types: [], uses: [] };

const loadRegistered = (address: string) => fetchAllPages<RegisteredContractorOut>(address, { firstPageBare: true });

/** What the form chooses from. */
export function useApplicationLists(contractorsOn: boolean) {
  // Asked for once: a later answer would undo what was chosen.
  const catalog = useApi<StaffCatalogOut>('/api/permits/catalog', { once: true });
  const permits = useApi<LinkCandidateOut[]>('/api/permits/link-candidates');
  const contractors = useLoaded<RegisteredContractorOut[]>('rows', contractorsOn ? '/api/permits/contractors/registered' : null, loadRegistered);
  return {
    catalog: catalog.data ?? NO_CATALOG, linkCandidates: listOf(permits.data), registeredContractors: listOf(contractors.data),
    failed: [
      { what: 'Permit types', meanwhile: undefined, ...catalog },
      { what: 'Your permits', meanwhile: 'None can be linked until then.', ...permits },
      { what: 'Registered contractors', meanwhile: 'You can also enter the contractor by hand.', ...contractors },
    ].filter((load) => load.error),
  };
}

export type SetStart = ReturnType<typeof useStartingAnswers>['setStart'];

/** What the form starts with: what a link names, what another page hands over, or the draft being continued. */
export function useStartingAnswers({ contact, catalog, typeId, useId }: {
  contact: { name: string; email: string; phone: string }; catalog: Catalog; typeId: number | null; useId: number | null;
}) {
  const [start, setStart] = useState<{ record: number | null; values: Application }>({
    record: null, values: { ...BLANK, applicant_name: contact.name, applicant_email: contact.email, applicant_phone: contact.phone },
  });
  const [draft, setDraft] = useState<Draft | null>(null);
  const [draftId, setDraftId] = useState<number | null>(null);
  const loadDraft = useApi<PermitDetailOut>(draftId ? `/api/permits/${draftId}` : null, { once: true });
  const saved = loadDraft.data;

  useEffect(() => {
    const handed = takeHandoff();
    if (handed.draftId) setDraftId(handed.draftId);
    setStart((now) => ({ ...now, values: { ...now.values, ...handed.details } }));
  }, []);
  useEffect(() => {
    // The type of a draft is what was saved with it.
    setStart((now) => (now.record ? now : { ...now, values: { ...now.values, ...preselected(catalog, typeId, useId) } }));
  }, [catalog, typeId, useId]);
  useEffect(() => {
    if (!saved || !['draft', 'needs_info'].includes(saved.status)) return;
    setDraft(draftOf(saved));
    setStart({ record: saved.id, values: answersOf(saved) });
  }, [saved]);

  const failed = [{ what: 'The application you were continuing', meanwhile: undefined, ...loadDraft }].filter((load) => load.error);
  return { start, setStart, draft, setDraft, failed };
}

/** Fills in the applicant's own details where they left a blank. A failure is not told: the blanks can be typed instead. */
export function useOwnDetails({ form, me, wanted, contractorsOn, setStart }: {
  form: ApplicationForm; me?: Me | null; wanted: boolean; contractorsOn: boolean; setStart: SetStart;
}) {
  const { data: registration } = useApi<MyContractorOut>(wanted && contractorsOn ? '/api/permits/contractors/mine' : null, { once: true });
  const { data: earlier } = useApi<PermitSummaryOut[]>(wanted ? '/api/permits/mine' : null, { once: true });
  const own = registration?.contractor;
  const latest = earlier?.[0];

  const fillFromRegistration = useEffectEvent((contractor: NonNullable<typeof own>) => {
    form.prefill(contactOf(contractor));
    const { contractor_id, contractor_name, contractor_license } = form.getValues();
    if (!contractor.id || contractor_id || contractor_name || contractor_license) return;
    // Never into a draft, which says itself who does the work.
    setStart((now) => (now.record ? now : { ...now, values: {
      ...now.values, contractor_id: String(contractor.id), contractor_name: contractor.business_name || '', contractor_license: contractor.license_number || '',
    } }));
  });
  const fillFromPermit = useEffectEvent((permit: PermitSummaryOut) => form.prefill(applicantOf(permit)));
  useEffect(() => { if (own) fillFromRegistration(own); }, [own]);
  useEffect(() => { if (latest) fillFromPermit(latest); }, [latest]);
  useLateContact(wanted ? me : null, ({ email }) => form.prefill({ applicant_email: email }));
}

/**
 * Names the applicant as the owner while the property is an address that their account says they own. For another
 * address the name is taken out again, unless it was changed. `name` is blank when staff apply for somebody else.
 */
export function useOwnerOfAddress({ form, me, draft, asked, name, address }: {
  form: ApplicationForm; me?: Me | null; draft: Draft | null; asked: boolean; name: string; address: string;
}) {
  const owns = asked && !draft?.correcting && Boolean(name) && (me?.addresses || []).some((a) => a.connection === 'owner' && addressText(a) === address.trim());
  const filled = useRef(false);
  const follow = useEffectEvent((isOwner: boolean) => {
    const { owner_name } = form.getValues();
    if (isOwner && !owner_name) {
      form.prefill({ owner_name: name });
      // A name that was taken out again counts as typing, which `prefill` leaves alone.
      if (!form.getValues().owner_name) form.set('owner_name', name);
      filled.current = true;
    } else if (!isOwner && filled.current) {
      filled.current = false;
      if (owner_name === name) form.set('owner_name', '');
    }
  });
  useEffect(() => follow(owns), [owns]);
}
