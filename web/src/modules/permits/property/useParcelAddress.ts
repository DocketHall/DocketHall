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

import { useEffect, useRef } from 'react';
import { openInstead, useEditAddress } from '../../../core/useEditAddress.js';
import { pushAppUrl } from '../../../core/useUrlTab.js';
import type { PropertyProfile } from '../detailTypes.js';
import { editValues } from './ProfileHeader.jsx';
import type { EditingParcel } from './ProfileHeader.jsx';

/** The part of the page's address that names a property. */
function propertyQuery(parcel: string, address: string) {
  const query = new URLSearchParams();
  if (parcel.trim()) query.set('parcel', parcel.trim());
  if (address.trim()) query.set('address', address.trim());
  return query.toString();
}

/** Shows the property that the page's address names, and gives the address of the one opened here. */
export function useParcelAddress({ initialParcel, initialAddress, setParcelId, setAddress, loadProfile, askAgain }: {
  initialParcel: string; initialAddress: string; setParcelId: (parcelId: string) => void; setAddress: (address: string) => void;
  loadProfile: (parcelId: string, address: string) => void; askAgain: () => Promise<unknown>;
}) {
  const shownRef = useRef('');
  useEffect(() => {
    const named = propertyQuery(initialParcel, initialAddress);
    if (named === shownRef.current) return;
    shownRef.current = named;
    setParcelId(initialParcel);
    setAddress(initialAddress);
    loadProfile(initialParcel, initialAddress);
  }, [initialParcel, initialAddress, setParcelId, setAddress, loadProfile]);

  return (parcelId: string, address: string) => openInstead(() => {
    setParcelId(parcelId);
    setAddress(address);
    loadProfile(parcelId, address);
    const named = propertyQuery(parcelId, address);
    if (named && named === shownRef.current) void askAgain();
    if (!named || named === shownRef.current) return;
    shownRef.current = named;
    if (location.pathname.startsWith('/app/')) pushAppUrl(`/app/properties?${named}`);
  });
}

/** Gives the form of the registered property on screen an address. */
export function useParcelEditAddress(
  profile: PropertyProfile | null, editing: EditingParcel | null, setEditing: (parcel: EditingParcel | null) => void,
) {
  const parcel = profile?.found ? profile.parcel : null;
  useEditAddress('parcel', {
    rows: parcel?.id ? [{ ...parcel, id: parcel.id }] : [], editingId: editing?.original?.id,
    open: (row) => setEditing(editValues(row)), close: () => setEditing(null),
  });
}
