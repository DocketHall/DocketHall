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

import { useEffect, useMemo } from 'react';
import { api, hasPermission, isAdministrator } from '../api.js';
import { expireFieldWork } from '../fieldWork.js';
import { saveKnownContact } from '../contactPrefill.js';
import { forgetOtherUsers } from '../session.js';
import { listOf, refresh, useLoaded } from '../loaded.js';
import { loadEnabledFrontendModules } from '../registry.js';
import type { FrontendModule } from '../registry.js';
import { applyTheme } from '../theme.js';
import { featuresFromModules, isFeatureOn } from '../features.js';
import { useApi, useEachApi } from '../useApi.js';
import type { BackupStatusOut, BrandingOut, MeOut, ModulesOut } from '../apiTypes/index.js';

/** What is installed, together with the pages of each module. */
async function loadModules(address: string) {
  const { modules, permissions_catalog: permissions } = await api<ModulesOut>(address);
  return { modules, permissions, pages: await loadEnabledFrontendModules(modules.map((m) => m.id)) };
}

const NO_PAGES: Record<string, FrontendModule> = {};

/** The numbers beside menu entries, by the name of the switch they belong to. */
function useBadges(me: MeOut | undefined, pages: Record<string, FrontendModule>, features: ReturnType<typeof featuresFromModules>) {
  const wanted = Object.values(pages).flatMap((mod) => (mod.badges || []).filter(
    (badge) => me && hasPermission(me, badge.permission) && isFeatureOn(features, mod.id, badge.name),
  ));
  const answers = useEachApi(wanted.map((badge) => badge.address));
  return Object.fromEntries(wanted.map((badge, i) => [badge.name, answers[i] === undefined ? 0 : badge.count(answers[i])]));
}

/** What this browser keeps for the person who is signed in. */
function useOwnTraces(me: MeOut | undefined) {
  useEffect(() => {
    if (!me) return;
    forgetOtherUsers(me);
    void expireFieldWork(me);
    const name = [me.first_name, me.last_name].filter(Boolean).join(' ');
    if (name || me.email) saveKnownContact({ name, email: me.email || '' });
  }, [me]);
}

/** The city's name, logo and colors. Without them the workspace still opens. */
function useCity() {
  const { data, loading } = useApi<BrandingOut>('/api/branding');
  useEffect(() => { if (data) applyTheme(data); }, [data]);
  const branding = {
    cityTitle: (data?.city_title || '').trim(), hasLogo: Boolean(data?.has_city_logo),
    logoVersion: data?.logo_version || '', demoMode: Boolean(data?.demo_mode),
  };
  return { branding, loading };
}

/**
 * Who is signed in, what is installed, and everything else the shell needs before drawing. After a change to any of
 * it, `refresh` its address, such as `/api/me` or `/api/modules`; nothing has to be handed down for that.
 */
export function useWorkspaceData() {
  const user = useApi<MeOut>('/api/me');
  const me = user.data;
  // The server refuses everything else until a first password is changed.
  const refused = Boolean(me?.must_change_password);
  const installed = useLoaded('one', refused ? null : '/api/modules', loadModules);
  const city = useCity();
  const backup = useApi<BackupStatusOut>(isAdministrator(me) && !refused ? '/api/backup/status' : null);
  const modulesMeta = listOf(installed.data?.modules);
  const frontendMods = installed.data?.pages ?? NO_PAGES;
  const features = useMemo(() => featuresFromModules(modulesMeta), [modulesMeta]);
  const badges = useBadges(me, frontendMods, features);

  useOwnTraces(me);

  let startup: 'loading' | 'ready' | 'error' = 'loading';
  if (me && installed.data && !city.loading) startup = 'ready';
  else if (user.error || installed.error) startup = 'error';

  return {
    me: me ?? null,
    modulesMeta,
    permissionsCatalog: listOf(installed.data?.permissions),
    frontendMods,
    features,
    badges,
    branding: city.branding,
    /** An answer that could not be renewed says nothing about being overdue. */
    overdueBackup: backup.data?.overdue && !backup.error ? backup.data : null,
    startup,
    startWorkspace: () => refresh(),
    sessionExpiresAt: me?.session_expires_at ?? null,
    setSessionExpiresAt: (expiresAt: string) => user.change((now) => ({ ...now, session_expires_at: expiresAt })),
  };
}
