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
import {
  loadCatalog, loadHandoff, loadLinkCandidates, loadOwnContact, loadOwnContractor, loadRegisteredContractors,
} from './loadApplication.js';
import type { Catalog, Me, ShowToast } from '../detailTypes.js';
import type { ApplicationSetters } from './useApplicationFields.js';

/** Loads the catalog and fills in whatever is already known about this application. */
export function useLoadApplication({ initialTypeId, initialUseId, me, forSomeoneElse, contractorsOn, set, showToast }: {
  initialTypeId?: number | null; initialUseId?: number | null; me?: Me | null; forSomeoneElse: boolean;
  contractorsOn: boolean; set: ApplicationSetters; showToast: ShowToast;
}) {
  const [catalog, setCatalog] = useState<Catalog>({ settings: {}, types: [], uses: [] });

  useEffect(() => {
    loadCatalog({ initialTypeId, initialUseId, setCatalog, set, showToast });
    loadLinkCandidates({ ...set, showToast });
    if (contractorsOn) loadRegisteredContractors({ ...set, showToast });
    if (contractorsOn && !forSomeoneElse) loadOwnContractor(set);
    if (!forSomeoneElse) loadOwnContact(set);
    loadHandoff({ set, showToast });
  }, [initialTypeId, initialUseId, showToast, forSomeoneElse, contractorsOn, set]);

  const { setApplicantEmail } = set;
  useEffect(() => {
    if (me?.email && !forSomeoneElse) {
      const email = me.email;
      setApplicantEmail(prev => prev || email.trim());
    }
  }, [me?.email, forSomeoneElse, setApplicantEmail]);

  return catalog;
}
