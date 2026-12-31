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
import { api } from '../../../core/api.js';
import { counted } from '../../../core/words.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { DiscoveredPdfsOut } from '../../../core/apiTypes/index.js';
import type { DiscoveredUrl } from '../types.js';
import type { ImportRun } from './useImportRun.js';

interface FoundUrls {
  items: DiscoveredUrl[];
  pageTitle: string;
  warnings: string[];
}

export type UrlDiscovery = ReturnType<typeof useUrlDiscovery>;

/** Finding PDF links on a web page or in a list, and choosing among them. */
export function useUrlDiscovery({ perform, showToast }: Pick<ImportRun, 'perform'> & { showToast: ShowToast }) {
  const [typed, setTyped] = useState({ page_url: '', urls_text: '' });
  const [found, setFound] = useState<FoundUrls>({ items: [], pageTitle: '', warnings: [] });
  const [selected, setSelected] = useState(() => new Set<string>());
  const [filter, setFilter] = useState('');

  const discover = (from: 'page_url' | 'urls_text') => perform(async () => {
    const res = await api<DiscoveredPdfsOut>('/api/codification/discover-urls', {
      method: 'POST',
      body: JSON.stringify({ page_url: '', urls_text: '', [from]: typed[from].trim() }),
    });
    const items: DiscoveredUrl[] = Array.isArray(res.items) ? res.items : [];
    setFound({ items, pageTitle: res.page_title || '', warnings: res.warnings || [] });
    setSelected(new Set(items.map((it) => it.url)));
    showToast(`Found ${counted(items.length, 'PDF link')}`, items.length ? 'ok' : 'error');
  });

  return { typed, setTyped, found, selected, setSelected, filter, setFilter, discover };
}
