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

import React, { useEffect, useState } from 'react';
import FilterChips from '../../../core/FilterChips.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import NotFoundNote from '../../../core/NotFoundNote.jsx';
import LoadError from '../../../core/LoadError.jsx';
import { useResultAnnouncement, countFound } from '../../../public/useResultAnnouncement.js';
import { useSettled } from '../../../core/loaded.js';
import { usePublicApi } from '../../../core/usePublicApi.js';
import DirectoryListings from './public/DirectoryListings.jsx';
import type { PublicDirectory } from '../types.js';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';
import type { PublicDirectoryOut } from '../../../core/apiTypes/index.js';

interface DirectoryPublicTabProps {
  features?: Record<string, boolean>;
  initialItemId?: string;
  onItemChange?: (id: string) => void;
}

function searchLabel(resources: boolean, faqs: boolean) {
  const kinds = ['contacts', ...(resources ? ['businesses', 'resources'] : []), ...(faqs ? ['FAQs'] : [])];
  return `Search ${kinds.length > 2 ? `${kinds.slice(0, -1).join(', ')}, or ${kinds.at(-1)}` : kinds.join(' or ')}`;
}

const PARTS = ['', 'all', 'contacts', 'boards', 'locations', 'faqs'];

/** Which part is shown. The address may name one, or something the directory does not have. */
function useLinkedPart(named: string, resources: boolean) {
  const known = PARTS.includes(named) || (named === 'resources' && resources);
  const linked = (known && named) || 'all';
  const [subTab, setSubTab] = useState(linked);
  useEffect(() => { setSubTab(linked); }, [linked]);
  return { known, subTab, setSubTab };
}

export default function DirectoryPublicTab({ features = {}, initialItemId = '', onItemChange }: DirectoryPublicTabProps) {
  const [q, setQ] = useState('');
  const { known, subTab, setSubTab } = useLinkedPart(initialItemId, features.resources !== false);
  const [resourceCat, setResourceCat] = useState('');

  const search = useSettled(q.trim(), 150);
  const params = new URLSearchParams();
  if (search) params.set('q', search);
  if (resourceCat) params.set('resource_category', resourceCat);
  const qs = params.toString();
  const directory = usePublicApi<PublicDirectoryOut>(`/api/directory/public${qs ? `?${qs}` : ''}`, {
    keep: true, // while filtering, the list stays, and the pressed button with it
    fallback: 'The directory could not be loaded.',
  });
  const data: PublicDirectory = { contacts: [], faqs: [], resources: [], boards: [], locations: [], ...directory.data };

  // FAQs are named only when the city has some. Once seen, they stay while a search finds none.
  const [seenFaqs, setSeenFaqs] = useState(false);
  if (data.faqs.length && !seenFaqs) setSeenFaqs(true);
  const searchWords = searchLabel(features.resources !== false, seenFaqs);

  const entryCount = data.contacts.length + data.faqs.length + data.resources.length + data.boards.length + data.locations.length;
  useResultAnnouncement(`${q}|${resourceCat}`, directory.asking || search !== q.trim() ? null : countFound(entryCount, 'directory entry', 'directory entries'));
  return (
    <div className="stack-lg">
      {!known && <NotFoundNote what="part of the directory" />}
      <div className="card">
        <div className="between wraps-head">
          <p className="muted flush">
            Find City Council &amp; staff contacts{features.resources !== false ? ', local businesses, and community resources' : ''}.
            {seenFaqs && ' Common questions are answered under FAQs.'}
          </p>
          <input
            aria-label={searchWords}
            placeholder={`${searchWords}…`}
            maxLength={SEARCH_LENGTH}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="field-lg"
          />
        </div>

        <FilterChips
          label="Part of the directory"
          className="cluster gap-below"
          choices={[
            { id: 'all', label: 'All' },
            { id: 'contacts', label: 'Staff & Council', count: data.contacts.length },
            ...(features.resources !== false ? [{ id: 'resources', label: 'Local Business & Resources', count: data.resources.length }] : []),
            { id: 'boards', label: 'Boards & Commissions', count: data.boards.length },
            { id: 'locations', label: 'Locations & Parks', count: data.locations.length },
            ...(seenFaqs || subTab === 'faqs' ? [{ id: 'faqs', label: 'FAQs', count: data.faqs.length }] : []),
          ]}
          value={subTab}
          onChange={(id) => {
            setSubTab(id);
            onItemChange?.(id === 'all' ? '' : id);
          }}
        />

        {directory.error ? (
          <LoadError message={directory.error} onRetry={directory.reload} />
        ) : directory.loading ? (
          <LoadingSkeleton variant="table" label="Loading directory…" />
        ) : (
          <DirectoryListings data={data} searched={Boolean(qs)} features={features} subTab={subTab} resourceCat={resourceCat} setResourceCat={setResourceCat} />
        )}
      </div>
    </div>
  );
}
