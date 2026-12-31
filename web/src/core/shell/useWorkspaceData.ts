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
import { api, hasPermission, isAdministrator } from '../api.js';
import { expireFieldWork } from '../fieldWork.js';
import { saveKnownContact } from '../contactPrefill.js';
import { forgetOtherUsers } from '../session.js';
import { loadEnabledFrontendModules } from '../registry.js';
import type { FrontendModule } from '../registry.js';
import type { BrandingPayload, ModuleStatusPayload, UserPayload } from '../types.js';
import { applyTheme } from '../theme.js';
import { featuresFromModules, isFeatureOn } from '../features.js';
import type { BackupStatusOut, BrandingOut, MeOut, ModulesOut, PermissionOut } from '../apiTypes/index.js';

/** The city's name and logo, the backup reminder and the numbers in the menu. */
function useCityStatus() {
  const [branding, setBranding] = useState(() => ({ cityTitle: '', hasLogo: false, logoVer: Date.now(), demoMode: false }));
  const [backupStatus, setBackupStatus] = useState<Pick<BackupStatusOut, 'overdue' | 'reminder_days' | 'days_since_backup' | 'last_backup_at'>>({ overdue: false, reminder_days: 0, days_since_backup: 0, last_backup_at: null });
  // The numbers beside menu entries, by the name of the switch they belong to.
  const [badges, setBadges] = useState<Record<string, number>>({});

  const applyBranding = useCallback((
    { cityTitle, hasLogo, logoVer, demoMode }: { cityTitle?: string; hasLogo?: boolean; logoVer?: number; demoMode?: boolean },
  ) => {
    const t = (cityTitle || '').trim();
    setBranding(prev => ({
      cityTitle: t,
      hasLogo: hasLogo ?? prev.hasLogo,
      logoVer: logoVer ?? prev.logoVer,
      demoMode: demoMode ?? prev.demoMode,
    }));
  }, []);

  const refreshBackupBanner = useCallback(async () => {
    try {
      const st = await api<BackupStatusOut>('/api/backup/status');
      setBackupStatus(st);
    } catch {
      setBackupStatus(prev => ({ ...prev, overdue: false }));
    }
  }, []);
  const setBadge = useCallback((name: string, count: number) => setBadges((all) => ({ ...all, [name]: count })), []);

  return { branding, applyBranding, backupStatus, refreshBackupBanner, badges, setBadge };
}

function contactOf(user: UserPayload | null | undefined) {
  const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(' ');
  if (fullName || user?.email) saveKnownContact({ name: fullName, email: user?.email || '' });
}

/** Who is signed in, what is installed, and everything else the shell needs before drawing. */
export function useWorkspaceData() {
  const [me, setMe] = useState<UserPayload | null>(null);
  const [modulesMeta, setModulesMeta] = useState<ModuleStatusPayload[]>([]);
  const [permissionsCatalog, setPermissionsCatalog] = useState<PermissionOut[]>([]);
  const [frontendMods, setFrontendMods] = useState<Record<string, FrontendModule>>({});
  const [startup, setStartup] = useState<'loading' | 'ready' | 'error'>('loading');
  const [sessionExpiresAt, setSessionExpiresAt] = useState<string | null>(null);
  const status = useCityStatus();
  const { applyBranding, refreshBackupBanner, setBadge } = status;

  const reloadModules = useCallback(async () => {
    const modResp = await api<ModulesOut>('/api/modules');
    const mods: ModuleStatusPayload[] = Array.isArray(modResp.modules) ? modResp.modules : [];
    setModulesMeta(mods);
    setPermissionsCatalog(Array.isArray(modResp.permissions_catalog) ? modResp.permissions_catalog : []);
    const loaded = await loadEnabledFrontendModules(mods.map(m => m.id));
    setFrontendMods(loaded);
  }, []);

  useEffect(() => {
    const onMeUpdated = (e: Event) => {
      const detail = (e as CustomEvent | undefined)?.detail;  // the only kind sent under this name
      if (!detail) return;
      setMe(prev => (prev ? { ...prev, ...detail } : prev));
    };
    window.addEventListener('dockethall:me-updated', onMeUpdated);
    return () => window.removeEventListener('dockethall:me-updated', onMeUpdated);
  }, []);

  const startWorkspace = useCallback(() => {
    setStartup('loading');
    return (async () => {
      const [user, modResp, brand] = await Promise.all([
        // The server refuses everything else until a first password is changed, so show who that is without the rest.
        api<MeOut>('/api/me').then((user) => { if (user?.must_change_password) setMe(user); return user; }),
        api<ModulesOut>('/api/modules'),
        api<BrandingOut>('/api/branding').catch((): BrandingPayload => ({})),
      ]);
      setMe(user);
      forgetOtherUsers(user);
      void expireFieldWork(user);
      contactOf(user);
      if (user?.session_expires_at) setSessionExpiresAt(user.session_expires_at);
      const mods: ModuleStatusPayload[] = Array.isArray(modResp.modules) ? modResp.modules : [];
      setModulesMeta(mods);
      setPermissionsCatalog(Array.isArray(modResp.permissions_catalog) ? modResp.permissions_catalog : []);
      applyBranding({
        cityTitle: brand.city_title || '',
        hasLogo: !!brand.has_city_logo,
        logoVer: Date.now(),
        demoMode: !!brand.demo_mode,
      });
      applyTheme(brand);

      const loaded = await loadEnabledFrontendModules(mods.map(m => m.id));
      setFrontendMods(loaded);

      if (isAdministrator(user)) {
        void refreshBackupBanner();
      }
      const features = featuresFromModules(mods);
      for (const mod of Object.values(loaded)) {
        for (const badge of mod.badges || []) {
          if (hasPermission(user, badge.permission) && isFeatureOn(features, mod.id, badge.name)) {
            badge.count().then((count) => setBadge(badge.name, count)).catch(() => {});
          }
        }
      }
      setStartup('ready');
    })().catch(() => setStartup('error'));
  }, [applyBranding, refreshBackupBanner, setBadge]);

  useEffect(() => { void startWorkspace(); }, [startWorkspace]);

  return {
    ...status, me, setMe, modulesMeta, permissionsCatalog, frontendMods, startup, startWorkspace, reloadModules,
    sessionExpiresAt, setSessionExpiresAt,
  };
}
