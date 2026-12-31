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

import React, { useState } from 'react';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { usePages } from '../../core/useApi.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import CitationHearingQueue from './CitationHearingQueue.jsx';
import { useEditAddress } from '../../core/useEditAddress.js';
import { usePageTitle } from '../../core/pageTitle.js';
import CitationHearingReview from './CitationHearingReview.jsx';
import type { CitationBill } from './types.js';
import type { BillOut } from '../../core/apiTypes/index.js';

const CITATION_NOTIFICATION_EVENTS = [
  {
    key: 'citations_contested',
    label: 'Citation Contested / Hearing Requested',
    description: 'Triggered when a resident contests a citation or requests a hearing online.',
    everyone: true,
  },
];

const PAGE_SIZE = 200;

export default function CitationsContestsTab() {
  const keepRef = useKeepFocus();
  const [filter, setFilter] = useState('contested');
  const queue = usePages<BillOut>(
    `/api/payments/bills?bill_type=citation&dispute_status=${filter === 'all' ? 'any' : filter}`, PAGE_SIZE,
    { fallback: 'Failed to load contested citations' },
  );
  const [reviewing, setReviewing] = useState<CitationBill | null>(null);
  const reviewHeadingRef = useViewFocus(reviewing?.id);
  usePageTitle(reviewing ? `Hearing Review: ${reviewing.reference_number}` : null);

  const close = () => setReviewing(null);
  // The email about a contest leads to ?edit=contest-<id>.
  useEditAddress('contest', { rows: queue.items, editingId: reviewing?.id, open: setReviewing, close });

  return (
    <div ref={keepRef} className="single-column">
      <div>
        <h1 className="flush">Contested &amp; Hearings</h1>
        <p className="muted gap-above-sm flush-bottom">
          Review online resident contest requests, record hearing outcomes, adjust fines, or dismiss citations.
        </p>
      </div>
      <CitationHearingQueue filter={filter} setFilter={setFilter} queue={queue} openReview={setReviewing} />

      {reviewing && (
        <CitationHearingReview key={reviewing.id} headingRef={reviewHeadingRef} citation={reviewing} onClose={close} />
      )}

      <ModuleNotificationsCard
        moduleId="citations"
        title="Citation Notifications"
        events={CITATION_NOTIFICATION_EVENTS}
      />
    </div>
  );
}
