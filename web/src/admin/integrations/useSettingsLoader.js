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

import { useCallback, useEffect, useState } from 'react';
import { api } from '../../core/api.js';

/**
 * Read the saved settings and hand each section's answer to its owner. The appliers must be stable.
 */
export function useSettingsLoader({ applyO365, applyGoogle, applyEmail, applySubscribers, applyGemini }) {
  // Sections whose saved settings could not be read. Saving one would overwrite what is stored.
  const [loadErrors, setLoadErrors] = useState(/** @type {Record<string, any>} */ ({}));

  const loadConfig = useCallback(async (only = null) => {
    const paths = {
      google: '/api/integrations/google-cloud',
      email: '/api/integrations/email',
      subscribers: '/api/subscriptions',
      gemini: '/api/ai/status',
      o365: '/api/integrations/o365',
    };
    // Reading one section again leaves what is typed in the others alone.
    const keys = only || Object.keys(paths);
    const results = await Promise.allSettled(keys.map((k) => api(paths[k])));
    const data = {};
    const errors = {};
    results.forEach((res, i) => {
      if (res.status === 'fulfilled') data[keys[i]] = res.value;
      else errors[keys[i]] = res.reason?.message || 'Could not load these settings.';
    });
    setLoadErrors((prev) => ({ ...Object.fromEntries(Object.entries(prev).filter(([k]) => !keys.includes(k))), ...errors }));
    const { google, email: em, subscribers: subs, gemini: ai, o365 } = data;
    if (o365) applyO365(o365);
    if (google) applyGoogle(google);
    if (em) applyEmail(em);
    if (subs) applySubscribers(subs);
    if (ai) applyGemini(ai);
  }, [applyO365, applyGoogle, applyEmail, applySubscribers, applyGemini]);

  useEffect(() => { loadConfig(); }, [loadConfig]);

  return { loadErrors, loadConfig };
}
