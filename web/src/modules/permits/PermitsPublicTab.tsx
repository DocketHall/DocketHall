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

import React, { useEffect, useMemo, useRef, useState } from 'react';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import LoadError from '../../core/LoadError.jsx';
import NotFoundNote from '../../core/NotFoundNote.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';
import { usePublicResource } from '../../core/usePublicResource.js';
import PermitLookupCard from './public/PermitLookupCard.jsx';
import PermitInstructions from './public/PermitInstructions.jsx';
import PermitUseCard from './public/PermitUseCard.jsx';
import type { UserPayload } from '../../core/types.js';
import type { CatalogType, PublicCatalog } from './types.js';
import { counted } from '../../core/words.js';
import { hasEveryWord } from '../../core/searchWords.js';
import type { CatalogOut } from '../../core/apiTypes/index.js';

const EMPTY_CATALOG: PublicCatalog = { settings: {}, types: [], uses: [] };

interface PermitsPublicTabProps {
  me?: UserPayload | null;
  onRequireAuth: (target: string, signUp: boolean, message: string) => void;
  /** The ID of the permit use to open the page at. */
  slug?: string;
}

export default function PermitsPublicTab({ me, onRequireAuth, slug = '' }: PermitsPublicTabProps) {
  const catalogRes = usePublicResource<CatalogOut>('/api/permits/public/catalog', { fallback: 'The permit catalog could not be loaded.' });
  const catalog: PublicCatalog = catalogRes.data || EMPTY_CATALOG;
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('');

  // An address such as /permits/12 opens the page at that permit, by filling in the search. Once for each address.
  const asked = catalog.uses?.find((u) => String(u.id) === slug);
  const opened = useRef('');
  useEffect(() => {
    if (!asked || opened.current === slug) return;
    opened.current = slug;
    setSearch(asked.name);
    setTypeFilter(String(asked.permit_type_id));
  }, [asked, slug]);

  const typesById = useMemo(() => {
    const map: Record<number, CatalogType> = {};
    for (const t of catalog.types || []) map[t.id] = t;
    return map;
  }, [catalog.types]);

  const filteredUses = useMemo(() => {
    return (catalog.uses || []).filter((u) => {
      if (typeFilter && String(u.permit_type_id) !== typeFilter) return false;
      return hasEveryWord(search, typesById[u.permit_type_id]?.name, u.name, u.description);
    });
  }, [catalog.uses, typeFilter, search, typesById]);

  const pg = usePagination(filteredUses, 24);
  const s = catalog.settings || {};

  function handleApply(typeId: number, useId: number) {
    const target = `/app/permits-apply?type=${encodeURIComponent(typeId)}&use=${encodeURIComponent(useId)}`;
    if (me) {
      const safeUrl = safeHttpUrl(target);
      if (safeUrl) location.assign(safeUrl);
    } else {
      onRequireAuth(target, false, 'Sign in or create a free applicant account to submit and track permit applications.');
    }
  }

  return (
    <div className="stack-lg">
      <PermitInstructions settings={s} />

      <PermitLookupCard />

      <div className="card">
        <div className="cluster-center gap-below">
          <ServiceIcon id="permits" size={20} badge />
          <h2 className="flush">Search Permits &amp; Apply Online</h2>
        </div>
        <div className="row gap-below">
          <div className="field field-main">
            <label htmlFor="pub-permit-search">Search Permit Type or Use</label>
            <input id="pub-permit-search" placeholder="e.g. Fence, Deck, Plumbing, Sign…" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className="field field-md">
            <label htmlFor="pub-permit-type">Permit Category</label>
            <select id="pub-permit-type" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
              <option value="">All Categories</option>
              {(catalog.types || []).map((t) => <option key={t.id} value={String(t.id)}>{t.name}</option>)}
            </select>
          </div>
        </div>
        {Boolean(slug) && catalogRes.data && !asked && <NotFoundNote what="permit type" hint="The city may no longer offer it. Search for another." />}
        {catalogRes.error && <LoadError message={catalogRes.error} onRetry={catalogRes.reload} />}
        {catalogRes.data && (
        <p className="muted small-text gap-below flush-top" role="status" aria-live="polite">
          Showing {counted(filteredUses.length, 'matching permit type')}
        </p>
        )}
        {catalogRes.loading ? (
          <LoadingSkeleton variant="table" label="Loading permit types…" />
        ) : !filteredUses.length ? !catalogRes.error && (
          <EmptyState role="status">No matching permit types found.</EmptyState>
        ) : (
          <div className="card-grid-auto" role="region" aria-label="Public permit types and fees">
            {pg.pageItems.map((u) => (
              <PermitUseCard key={u.id} u={u} type={typesById[u.permit_type_id]} onApply={handleApply} />
            ))}
          </div>
        )}
        <Pagination
          page={pg.page}
          totalPages={pg.totalPages}
          totalItems={pg.totalItems}
          pageSize={pg.pageSize}
          onPageChange={pg.setPage}
          onPageSizeChange={pg.setPageSize}
          pageSizeOptions={[24, 48, 96]}
        />
      </div>
    </div>
  );
}
