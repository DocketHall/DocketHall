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

import { useCallback, useEffect, useState } from 'react';
import { useLoad } from '../../../core/useLoad.js';
import {
  loadCatalog, loadDraft, loadLinkCandidates, loadOwnContact, loadOwnContractor, loadRegisteredContractors, takeHandoff,
} from './loadApplication.js';
import { useLateContact } from '../../../core/contactPrefill.js';
import type { Catalog, Me } from '../detailTypes.js';
import type { ApplicationSetters } from './useApplicationFields.js';

/** Loads the catalog and fills in whatever is already known about this application. */
export function useLoadApplication({ initialTypeId, initialUseId, me, forSomeoneElse, contractorsOn, set }: {
  initialTypeId?: number | null; initialUseId?: number | null; me?: Me | null; forSomeoneElse: boolean;
  contractorsOn: boolean; set: ApplicationSetters;
}) {
  const [catalog, setCatalog] = useState<Catalog>({ settings: {}, types: [], uses: [] });
  const [draftId, setDraftId] = useState<number | null>(null);

  const readCatalog = useCallback(
    () => loadCatalog({ initialTypeId, initialUseId, setCatalog, set }), [initialTypeId, initialUseId, set],
  );
  const readPermits = useCallback(() => loadLinkCandidates(set), [set]);
  const readContractors = useCallback(async () => { if (contractorsOn) await loadRegisteredContractors(set); }, [contractorsOn, set]);
  const readDraft = useCallback(async () => { if (draftId) await loadDraft(draftId, set); }, [draftId, set]);
  const loads: ({ what: string; meanwhile?: string } & ReturnType<typeof useLoad>)[] = [
    { what: 'The application you were continuing', ...useLoad(readDraft) },
    { what: 'Permit types', ...useLoad(readCatalog) },
    { what: 'Your permits', meanwhile: 'None can be linked until then.', ...useLoad(readPermits) },
    { what: 'Registered contractors', meanwhile: 'You can also enter the contractor by hand.', ...useLoad(readContractors) },
  ];

  useEffect(() => {
    if (contractorsOn && !forSomeoneElse) loadOwnContractor(set);
    if (!forSomeoneElse) loadOwnContact(set);
    const handed = takeHandoff(set);
    if (handed) setDraftId(handed);
  }, [initialTypeId, initialUseId, forSomeoneElse, contractorsOn, set]);

  useLateContact(forSomeoneElse ? null : me, ({ email }) => set.setApplicantEmail((typed) => typed || email));

  return { catalog, failed: loads.filter((l) => l.loadError) };
}
