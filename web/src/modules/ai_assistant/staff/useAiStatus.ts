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
import type { AiStatusOut } from '../../../core/apiTypes/index.js';

const DEFAULT_MODELS = [
  'gemini-3.5-flash-lite',
  'gemini-3.1-flash-lite',
  'gemini-3.8-flash',
  'gemini-3.8-pro',
  'muse-ember-1.1',
];

/** Whether the assistant is set up, refreshed when its settings change. */
export function useAiStatus() {
  const [status, setStatus] = useState({
    configured: false,
    can_configure: false,
    model: 'gemini-3.8-flash',
    available_models: DEFAULT_MODELS,
    external_search_urls: [] as string[],
    loading: true,
  });

  useEffect(() => {
    const loadStatus = () => {
      api<AiStatusOut>('/api/ai/status')
        .then((d) => {
          setStatus({
            configured: !!d?.configured,
            can_configure: !!d?.can_configure,
            model: d?.model || 'gemini-3.8-flash',
            available_models: Array.isArray(d?.available_models) && d.available_models.length ? d.available_models : DEFAULT_MODELS,
            external_search_urls: Array.isArray(d?.external_search_urls) ? d.external_search_urls : [],
            loading: false,
          });
        })
        .catch(() => setStatus((s) => ({ ...s, loading: false })));
    };
    loadStatus();
    window.addEventListener('dockethall:ai-config-changed', loadStatus);
    return () => window.removeEventListener('dockethall:ai-config-changed', loadStatus);
  }, []);

  return status;
}
