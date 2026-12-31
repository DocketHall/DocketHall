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
import type { AiConfig, AiStatus, EmailConfig, GoogleConfig, O365Config, SubscriberData } from './types.js';

export type SettingsSection = 'google' | 'email' | 'subscribers' | 'gemini' | 'o365';

interface SavedSections {
  google?: GoogleConfig;
  email?: EmailConfig;
  subscribers?: SubscriberData;
  gemini?: AiStatus;
  o365?: O365Config;
}

interface Appliers {
  applyO365: (saved: O365Config) => void;
  applyGoogle: (saved: GoogleConfig) => void;
  applyEmail: (saved: EmailConfig) => void;
  applySubscribers: (saved: SubscriberData) => void;
  applyGemini: (saved: AiConfig) => void;
}

/**
 * Read the saved settings and hand each section's answer to its owner. The appliers must be stable.
 */
export function useSettingsLoader({ applyO365, applyGoogle, applyEmail, applySubscribers, applyGemini }: Appliers) {
  // Sections whose saved settings could not be read. Saving one would overwrite what is stored.
  const [loadErrors, setLoadErrors] = useState<Partial<Record<string, string>>>({});

  const loadConfig = useCallback(async (only: SettingsSection[] | null = null) => {
    const paths: Record<SettingsSection, string> = {
      google: '/api/integrations/google-cloud',
      email: '/api/integrations/email',
      subscribers: '/api/subscriptions',
      gemini: '/api/ai/status',
      o365: '/api/integrations/o365',
    };
    // Reading one section again leaves what is typed in the others alone.
    // Object.keys widens to string; paths has exactly these keys.
    const keys = only || (Object.keys(paths) as SettingsSection[]);
    const results = await Promise.allSettled(keys.map((k) => api(paths[k])));
    const data: Partial<Record<SettingsSection, unknown>> = {};
    const errors: Partial<Record<string, string>> = {};
    results.forEach((res, i) => {
      if (res.status === 'fulfilled') data[keys[i]] = res.value;
      else errors[keys[i]] = res.reason?.message || 'Could not load these settings.';
    });
    setLoadErrors((prev) => ({ ...Object.fromEntries(Object.entries(prev).filter(([k]) => !(keys as string[]).includes(k))), ...errors }));
    const { google, email: em, subscribers: subs, gemini: ai, o365 } = data as SavedSections; // each path answers in its section's shape
    if (o365) applyO365(o365);
    if (google) applyGoogle(google);
    if (em) applyEmail(em);
    if (subs) applySubscribers(subs);
    if (ai) applyGemini(ai);
  }, [applyO365, applyGoogle, applyEmail, applySubscribers, applyGemini]);

  useEffect(() => { void loadConfig(); }, [loadConfig]);

  return { loadErrors, loadConfig };
}
