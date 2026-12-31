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
import { api } from '../../../core/api.js';
import type { SurveyLookup } from '../detailTypes.js';
import type { SurveyLookupOut } from '../../../core/apiTypes/index.js';

/** The latest survey the city has on file for the address or parcel, or null. */
export function useSurveyNotice(propertyAddress: string, parcelId: string) {
  const [surveyNotice, setSurveyNotice] = useState<SurveyLookup | null>(null);
  useEffect(() => {
    const addr = propertyAddress.trim();
    const pid = parcelId.trim();
    if (addr.length < 4 && !pid) {
      setSurveyNotice(null);
      return undefined;
    }
    let active = true;
    const timer = setTimeout(() => {
      const qs = new URLSearchParams();
      if (addr) qs.set('address', addr);
      if (pid) qs.set('parcel_id', pid);
      api<SurveyLookupOut>(`/api/permits/surveys/lookup?${qs.toString()}`)
        .then((res) => { if (active) setSurveyNotice(res?.count > 0 ? res.latest : null); })
        .catch(() => { if (active) setSurveyNotice(null); });
    }, 300);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [propertyAddress, parcelId]);
  return surveyNotice;
}
