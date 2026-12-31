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

import { useState } from 'react';
import { FIELD_TABS, inspectorStorageKeys } from './inspector/storage.js';
import { useFieldPhotoQueue } from './inspector/useFieldPhotoQueue.js';
import { useInspectionSync } from './inspector/useInspectionSync.js';
import { useOnline } from './inspector/useOnline.js';
import { loadQueue, useQueueLoading } from './inspector/useQueueLoading.js';
import { useVisitDrafts } from './inspector/useVisitDrafts.js';
import InspectorHeader from './inspector/InspectorHeader.jsx';
import QueueView from './inspector/QueueView.jsx';
import InspectionDetail from './inspector/InspectionDetail.jsx';
import { useOpenRecord, useTab } from '../../core/address.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import type { UserPayload } from '../../core/types.js';
import NotFoundNote from '../../core/NotFoundNote.jsx';

const TITLES: Record<string, string> = { today: 'Today', mine: 'My Inspections', scheduled: 'Scheduled', map: 'Map', completed: 'Completed', cancelled: 'Cancelled' };

interface FieldInspectorPageProps {
  me?: UserPayload | null;
}

export default function FieldInspectorPage({ me }: FieldInspectorPageProps) {
  const keepRef = useKeepFocus();
  const { scope, draftsKey, cacheKey, parcelsKey } = inspectorStorageKeys(me);
  const [tab, setTab] = useTab('field-inspector', FIELD_TABS);
  const [search, setSearch] = useState('');
  const [selectedId, setSelectedId] = useOpenRecord(`field-inspector/${tab}`, {
    closed: tab === 'today' ? 'field-inspector' : `field-inspector/${tab}`,
  });
  const headingRef = useViewFocus(selectedId);
  const online = useOnline();
  const { drafts, latestDrafts, updateDrafts } = useVisitDrafts(draftsKey);
  const { photos, addPhotos, removePhoto, uploadPhoto } = useFieldPhotoQueue({ scope, latestDrafts, updateDrafts });
  const { queue, parcels, loading, loadError } = useQueueLoading({ cacheKey, parcelsKey });

  // Sending records the result and emails the applicant, so only visits the inspector submitted go out.
  const draftIds = new Set(Object.keys(drafts).filter((id) => !drafts[id].finished));
  const pendingIds = new Set([...Object.keys(drafts).filter((id) => drafts[id].finished), ...photos.map((p) => String(p.inspectionId))]);
  const { syncing, syncAll, syncErrors, setSyncErrors } = useInspectionSync({
    me, online, queue, pendingIds, photos, latestDrafts, updateDrafts, uploadPhoto,
  });

  const open = queue.find((i) => i.id === selectedId);
  usePageTitle(open ? `${open.inspection_type}: ${open.property_address || open.permit_number}` : TITLES[tab]);

  return (
    <section ref={keepRef} id="section-field-inspector" className="page-narrow">
      <InspectorHeader
        online={online} waiting={pendingIds.size} syncing={syncing} syncAll={syncAll} syncErrors={syncErrors} loading={loading} loadError={loadError}
      />

      {!open && Boolean(selectedId) && !loading && !loadError && <NotFoundNote what="inspection" hint="Only the visits still to be made are listed here." />}
      {open ? (
        <InspectionDetail
          key={open.id}
          ins={open}
          draft={drafts[String(open.id)]}
          me={me}
          scope={scope}
          online={online}
          headingRef={headingRef}
          updateDrafts={updateDrafts}
          photos={photos.filter((p) => p.inspectionId === open.id)}
          addPhotos={addPhotos}
          removePhoto={removePhoto}
          uploadPhoto={uploadPhoto}
          onBack={() => setSelectedId(null)}
          onSubmitted={async (photoErrors) => {
            setSyncErrors(photoErrors);
            await loadQueue();
            setSelectedId(null, { saved: true });
          }}
        />
      ) : (
        <QueueView
          tab={tab}
          setTab={setTab}
          search={search}
          setSearch={setSearch}
          queue={queue}
          parcels={parcels}
          loading={loading}
          me={me}
          draftIds={draftIds}
          pendingIds={pendingIds}
          onOpen={setSelectedId}
        />
      )}
    </section>
  );
}
