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

import { useCallback, useEffect, useMemo, useState } from 'react';
import { publicData } from '../../../core/publicRequest.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { publicJson } from '../../../public/publicJson.js';

/** The published meetings, which have accessible versions, and the board, year and word filters over them. */
export function useAgendaList() {
  const [agendas, setAgendas] = useState([]);
  const [companionKeys, setCompanionKeys] = useState(() => new Set());
  const [updatingKeys, setUpdatingKeys] = useState(() => new Set());
  const [archivedKeys, setArchivedKeys] = useState(() => new Set());
  const [loading, setLoading] = useState(true);
  const [loadErr, setLoadErr] = useState('');
  const [q, setQ] = useState('');
  const [bodyFilter, setBodyFilter] = useState('');
  const [yearFilter, setYearFilter] = useState('');

  const loadAgendas = useCallback(async () => {
    setLoading(true);
    setLoadErr('');
    try {
      setAgendas(await fetchAllPages('/api/agendas/public', {
        rowsOf: (answer) => answer.items || [],
        load: (url) => publicJson(url, {}, 'Agendas could not be loaded.'),
        firstPageBare: true,
      }));
    } catch (e) {
      setLoadErr(e.message || 'Agendas could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAgendas();
    publicData('/api/pdf/public/companions?source_type=agenda_packet,agenda_minutes', { items: [] })
      .then((d) => {
        const keys = (list) => new Set((list || []).map((c) => `${c.source_type}:${c.source_id}`));
        setCompanionKeys(keys(d.items));
        setUpdatingKeys(keys(d.updating));
        setArchivedKeys(keys(d.archived));
      })
      .catch(() => setCompanionKeys(new Set()));
  }, [loadAgendas]);

  const bodyOptions = useMemo(() => {
    const set = new Set();
    for (const a of agendas) {
      if (a.body) set.add(a.body);
    }
    return [...set].sort((a, b) => a.localeCompare(b));
  }, [agendas]);

  const yearOptions = useMemo(() => {
    const set = new Set();
    for (const a of agendas) {
      const y = (a.meeting_date || '').slice(0, 4);
      if (/^\d{4}$/.test(y)) set.add(y);
    }
    return [...set].sort((a, b) => b.localeCompare(a));
  }, [agendas]);

  const filtered = useMemo(() => {
    const ql = q.trim().toLowerCase();
    return agendas.filter((a) => {
      if (bodyFilter && a.body !== bodyFilter) return false;
      if (yearFilter && !(a.meeting_date || '').startsWith(yearFilter)) return false;
      if (ql && !`${a.title} ${a.body || ''} ${a.meeting_date || ''}`.toLowerCase().includes(ql)) return false;
      return true;
    });
  }, [agendas, q, bodyFilter, yearFilter]);

  return {
    companionKeys, updatingKeys, archivedKeys, loading, loadErr, loadAgendas, q, setQ, bodyFilter, setBodyFilter,
    yearFilter, setYearFilter, bodyOptions, yearOptions, filtered,
  };
}
