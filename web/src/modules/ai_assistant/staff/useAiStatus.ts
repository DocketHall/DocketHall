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

import { listOf } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import type { AiStatusOut } from '../../../core/apiTypes/index.js';

const DEFAULT_MODELS = [
  'gemini-3.5-flash-lite',
  'gemini-3.1-flash-lite',
  'gemini-3.8-flash',
  'gemini-3.8-pro',
  'muse-ember-1.1',
];

/** Whether the assistant is set up. */
export function useAiStatus() {
  const { data, loading } = useApi<AiStatusOut>('/api/ai/status');

  return {
    configured: Boolean(data?.configured),
    can_configure: Boolean(data?.can_configure),
    model: data?.model || 'gemini-3.8-flash',
    available_models: data?.available_models?.length ? data.available_models : DEFAULT_MODELS,
    external_search_urls: listOf(data?.external_search_urls),
    loading,
  };
}
