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

import React, { useEffect, useRef, useState } from 'react';
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import LoadError from '../../core/LoadError.jsx';
import { applyTheme } from '../../core/theme.js';
import { useApi } from '../../core/useApi.js';
import { useSpokenMessage } from '../../core/useSpokenMessage.js';
import HomeServiceCards from './HomeServiceCards.jsx';
import HomepageTab from './HomepageTab.jsx';
import IdentityTab from './IdentityTab.jsx';
import { changedSettings, formFromBranding, themeOf } from './settings.js';
import ThemeTab from './ThemeTab.jsx';
import type { ThemeColors, StatusLine } from './types.js';
import type { BrandingOut, SavedBrandingOut } from '../../core/apiTypes/index.js';

const said = (text: string): StatusLine => ({ text, isError: false });

/** A theme that was tried and not saved ends with the page. */
function useSavedThemeAfterwards(saved: ThemeColors | null) {
  const theme = useRef(saved);
  useEffect(() => { theme.current = saved; });
  useEffect(() => () => {
    if (theme.current) applyTheme(theme.current);
  }, []);
}

/** One form over three tabs, with one Save. */
export default function BrandingCard({ tab }: { tab: string }) {
  const branding = useApi<BrandingOut>('/api/branding', { fallback: 'Could not load the current settings.' });
  const loaded = Boolean(branding.data);
  const saved = formFromBranding(branding.data ?? null);
  const [msg, setMsg] = useState<StatusLine>(said(''));
  useSpokenMessage(msg);
  useSavedThemeAfterwards(loaded ? themeOf(saved) : null);
  const form = useAppForm({
    values: saved,
    within: '/app/preferences-general',
    send: async (values, { opened }) => {
      if (!loaded) return NOT_SENT;
      const changes = changedSettings(saved, values);
      if (!Object.keys(changes).length) {
        setMsg(said('No changes to save.'));
        return NOT_SENT;
      }
      setMsg(said(''));
      return api<SavedBrandingOut>('/api/branding', { method: 'PUT', body: JSON.stringify(changes), opened });
    },
    done: (res) => {
      branding.change((now) => ({ ...now, ...res }));
      applyTheme(themeOf(formFromBranding(res)));
      setMsg(said('General preferences saved.'));
    },
  });

  return (
    <div className="card">
      {branding.error && (
        <LoadError message={`The current settings could not be loaded, so nothing can be saved yet. ${branding.error}`} onRetry={branding.reload} />
      )}
      <Form of={form}>
        {tab === 'identity' && <IdentityTab form={form} branding={branding} setMsg={setMsg} />}

        {tab === 'homepage' && <HomepageTab form={form} />}

        {tab === 'theme' && <ThemeTab form={form} />}

        <div className="divided">
          <HomeServiceCards form={form} />
        </div>

        <BusyButton type="submit" className="btn primary" busy={!loaded || form.busy}>
          {form.busy ? 'Saving…' : 'Save General Preferences'}
        </BusyButton>
        {msg.text && (
          <div className={msg.isError ? 'error-msg' : 'ok-msg'} role={msg.isError ? 'alert' : undefined}>{msg.text}</div>
        )}
      </Form>
    </div>
  );
}
