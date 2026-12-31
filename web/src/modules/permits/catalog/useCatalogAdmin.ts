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

import { useCallback, useRef, useState } from 'react';
import { useSubmit } from '../../../core/useSubmit.js';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { useUrlTab } from '../../../core/useUrlTab.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import { useLoad } from '../../../core/useLoad.js';
import { PERMIT_ADMIN_TABS } from './constants.js';
import type { PermitType, PermitUse, PortalSettings } from '../detailTypes.js';
import type { PortalSettingsOut, StaffCatalogOut } from '../../../core/apiTypes/index.js';

export type CatalogAdmin = ReturnType<typeof useCatalogAdmin>;

export function useCatalogAdmin(initialTab?: string) {
  const [settings, setSettings] = useState<PortalSettings>({
    general_instructions: '',
    required_documents_note: '',
    fee_schedule_url: '',
    fee_schedule_label: '',
    payment_instructions: '',
    payment_url: '',
    valuation_brackets: [],
  });
  const [types, setTypes] = useState<PermitType[]>([]);
  const [uses, setUses] = useState<PermitUse[]>([]);

  const [newTypeName, setNewTypeName] = useState('');
  const [newTypeKind, setNewTypeKind] = useState('construction');
  const [newTypeExpRule, setNewTypeExpRule] = useState('none');
  const [expandSignal, setExpandSignal] = useState<{ open: boolean; v: number } | null>(null);
  const [msg, setMsg] = useState({ text: '', isError: false });
  const showToast = useToast();

  const settingsLoadedRef = useRef(false);
  const [openedSettings, setOpenedSettings] = useState<PortalSettings | null>(null);

  const loadCatalog = useCallback(async () => {
    const data = await api<StaffCatalogOut>('/api/permits/admin/catalog');
    // Reloading after a catalog change must not discard unsaved portal or bracket edits.
    if (data.settings && !settingsLoadedRef.current) {
      settingsLoadedRef.current = true;
      setSettings(data.settings);
      setOpenedSettings(data.settings);
    }
    const tList = Array.isArray(data.types) ? data.types : [];
    setTypes(tList);
    setUses(Array.isArray(data.uses) ? data.uses : []);
  }, []);

  const { loadError, reload: loadFirst } = useLoad(loadCatalog, 'The permit settings could not be loaded.');

  const [typeError, setTypeError] = useState<unknown>(null);
  const [settingsError, setSettingsError] = useState<unknown>(null);
  const saveSettings = async (successText: string) => {
    setSettingsError(null);
    setMsg({ text: '', isError: false });
    try {
      const updated = await api<PortalSettingsOut>('/api/permits/admin/settings', {
        method: 'PUT',
        body: JSON.stringify(settings),
        opened: openedSettings,
      });
      if (updated) {
        setSettings(updated);
        setOpenedSettings(updated);
      }
      setMsg({ text: successText, isError: false });
      showToast(successText, 'ok');
    } catch (err) {
      setSettingsError(err);
    }
  };

  const [savingSettings, handleSaveSettings] = useSubmit(() => saveSettings('Portal settings saved.'));
  const [savingBrackets, handleSaveBrackets] = useSubmit(() => saveSettings('Valuation fee brackets saved.'));

  const [tab, setTab] = useUrlTab('preferences-permits', PERMIT_ADMIN_TABS, 'catalog', initialTab);

  const titles: Record<string, string> = { catalog: 'Catalog', portal: 'Portal Settings', notifications: 'Notifications' };
  usePageTitle(titles[tab]);

  return { showToast, settingsLoadedRef, loadCatalog, savingSettings, handleSaveSettings, savingBrackets, handleSaveBrackets, settings, setSettings, types, setTypes, uses, setUses, newTypeName, setNewTypeName, newTypeKind, setNewTypeKind, newTypeExpRule, setNewTypeExpRule, expandSignal, setExpandSignal, msg, setMsg, loadError, loadFirst, typeError, setTypeError, settingsError, setSettingsError, tab, setTab };
}
