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

import { useInspectorState } from './inspector/useInspectorState.js';
import { useFieldPhotoQueue } from './inspector/useFieldPhotoQueue.js';
import { useQueueLoading } from './inspector/useQueueLoading.js';
import { useInspectionSync } from './inspector/useInspectionSync.js';
import { useActiveInspection } from './inspector/useActiveInspection.js';
import { useInspectionActions } from './inspector/useInspectionActions.js';
import InspectorHeader from './inspector/InspectorHeader.jsx';
import QueueView from './inspector/QueueView.jsx';
import InspectionDetail from './inspector/InspectionDetail.jsx';
import type { UserPayload } from '../../core/types.js';
import NotFoundNote from '../../core/NotFoundNote.jsx';

interface FieldInspectorPageProps {
  me?: UserPayload | null;
  initialTab?: string;
  initialInspectionId?: number | null;
}

export default function FieldInspectorPage({ me, initialTab = '', initialInspectionId = null }: FieldInspectorPageProps) {
  const state = useInspectorState({ me, initialTab, initialInspectionId });
  const loaded = useQueueLoading(useFieldPhotoQueue(state));
  const vm = useInspectionActions(useActiveInspection(useInspectionSync(loaded)));
  const { keepRef, activeIns, loading, loadError, selectedId } = vm;

  return (
    <section ref={keepRef} id="section-field-inspector" className="page-narrow">
      <InspectorHeader vm={vm} />

      {!activeIns && Boolean(selectedId) && !loading && !loadError && <NotFoundNote what="inspection" hint="Only the visits still to be made are listed here." />}
      {!activeIns ? <QueueView vm={vm} /> : <InspectionDetail vm={vm} />}
    </section>
  );
}
