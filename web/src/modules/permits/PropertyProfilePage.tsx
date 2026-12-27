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

import React, { useEffect, useMemo, useState } from 'react';
import LoadError from '../../core/LoadError.jsx';
import { useToast } from '../../core/toast.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import CodeCasesCard from './property/CodeCasesCard.jsx';
import ComplianceCard from './property/ComplianceCard.jsx';
import InspectionsCard from './property/InspectionsCard.jsx';
import ParcelForm from './property/ParcelForm.jsx';
import ParcelMapCard from './property/ParcelMapCard.jsx';
import PermitsCard from './property/PermitsCard.jsx';
import ProfileHeader from './property/ProfileHeader.jsx';
import PropertySearchCard from './property/PropertySearchCard.jsx';
import SurveysCard from './property/SurveysCard.jsx';
import { useParcelDirectory } from './property/useParcelDirectory.js';
import { useParcelMap } from './property/useParcelMap.js';
import { useParcelSave } from './property/useParcelSave.js';
import { useProfileLoader } from './property/useProfileLoader.js';
import { useSurveyUpload } from './property/useSurveyUpload.js';

import type { PropertyProfile } from './detailTypes.js';
import type { EditingParcel } from './property/ProfileHeader.jsx';
import NotFoundNote from '../../core/NotFoundNote.jsx';

export { pointBounds } from './property/mapGeometry.js';

interface PropertyProfilePageProps {
  onNavigate: (section: string) => void;
  initialParcel?: string;
  initialAddress?: string;
}

export default function PropertyProfilePage({ onNavigate, initialParcel = '', initialAddress = '' }: PropertyProfilePageProps) {
  const keepRef = useKeepFocus();
  const [parcelId, setParcelId] = useState(initialParcel);
  const [address, setAddress] = useState(initialAddress);
  const [profile, setProfile] = useState<PropertyProfile | null>(null);
  const profileHeadingRef = useViewFocus(profile?.found ? profile.parcel.parcel_id : null);
  const [editingParcel, setEditingParcel] = useState<EditingParcel | null>(null);
  const parcelHeadingRef = useViewFocus(editingParcel ? editingParcel.original?.parcel_id || 'new' : null);
  const showToast = useToast();
  const { parcels, mapParcels, parcelsError, mapError, loadParcels, mapRegion, setMapRegion } = useParcelDirectory();
  const allParcels = useMemo(() => (mapParcels.length > 0 ? mapParcels : parcels), [mapParcels, parcels]);
  const map = useParcelMap({ mapParcels, mapRegion, parcelId, address });
  const { loading, loadProfile, profileError, retryProfile } = useProfileLoader(setProfile);

  useEffect(() => {
    if (initialParcel || initialAddress) {
      setParcelId(initialParcel);
      setAddress(initialAddress);
      loadProfile(initialParcel, initialAddress);
    }
  }, [initialParcel, initialAddress, loadProfile]);

  usePageTitle(profile?.found ? profile.parcel.address || `Parcel ${profile.parcel.parcel_id}` : null);

  const openParcel = (pid: string, addr: string) => {
    setParcelId(pid);
    setAddress(addr);
    loadProfile(pid, addr);
  };
  const { parcelError, savingParcel, saveParcel } = useParcelSave({ editingParcel, setEditingParcel, openParcel, loadParcels, showToast });
  const survey = useSurveyUpload({ profile, loadProfile, showToast });
  const addProperty = () => setEditingParcel({
    parcel_id: parcelId.trim(),
    address: address.trim(),
    owner_name: '',
    lot: '',
    block: '',
    section: '',
    zoning_district: '',
    building_name: '',
    suite_name: '',
    notes: '',
  });

  return (
    <section ref={keepRef} id="section-properties">
      <div className="between gap-below">
        <div>
          <h1 className="flush">Property &amp; Parcel Profile</h1>
          <p className="muted subtitle">
            Unified property history linking Permits, Field Inspections, Recurring Compliance Programs, and Code Enforcement cases.
          </p>
        </div>
        <button type="button" className="btn sm" aria-expanded={map.showMap} onClick={() => map.setShowMap((v) => !v)}>
          {map.showMap ? 'Hide Parcel & GIS Map' : 'Interactive Parcel / GIS Map'}
        </button>
      </div>

      {map.showMap && (
        <ParcelMapCard mapError={mapError} onRetry={loadParcels} map={map} mapParcels={mapParcels} mapRegion={mapRegion} setMapRegion={setMapRegion} openParcel={openParcel} />
      )}

      <PropertySearchCard
        parcelId={parcelId}
        setParcelId={setParcelId}
        address={address}
        setAddress={setAddress}
        allParcels={allParcels}
        loading={loading}
        parcelsError={parcelsError}
        loadParcels={loadParcels}
        loadProfile={loadProfile}
        openParcel={openParcel}
        onAdd={addProperty}
      />

      {editingParcel && (
        <ParcelForm
          editingParcel={editingParcel}
          // The form is open only while there is a parcel to change.
          setEditingParcel={setEditingParcel as (change: (parcel: EditingParcel) => EditingParcel) => void}
          headingRef={parcelHeadingRef}
          parcelError={parcelError}
          savingParcel={savingParcel}
          onSubmit={saveParcel}
          onCancel={() => setEditingParcel(null)}
        />
      )}

      {profileError && <LoadError what="This property" message={profileError} onRetry={retryProfile} />}
      {profile && !profile.found && <NotFoundNote what="property" hint="The city has no parcel, permit or case with this parcel ID or address. Check it, or add the property." />}
      {profile?.found && (
        <>
          <ProfileHeader profile={profile} headingRef={profileHeadingRef} onEdit={setEditingParcel} />
          <PermitsCard profile={profile} onNavigate={onNavigate} />
          <SurveysCard profile={profile} survey={survey} />
          <InspectionsCard profile={profile} />
          <ComplianceCard profile={profile} />
          <CodeCasesCard profile={profile} onNavigate={onNavigate} />
        </>
      )}
    </section>
  );
}
