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

import { useState, type SetStateAction } from 'react';
import { useSubmit } from '../../../core/useSubmit.js';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { useUrlTab } from '../../../core/useUrlTab.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import { listOf } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { PERMIT_ADMIN_TABS } from './constants.js';
import type { PortalSettings } from '../detailTypes.js';
import type { PortalSettingsOut, StaffCatalogOut } from '../../../core/apiTypes/index.js';

export type CatalogAdmin = ReturnType<typeof useCatalogAdmin>;

const NO_SETTINGS: PortalSettings = {
  general_instructions: '',
  required_documents_note: '',
  fee_schedule_url: '',
  fee_schedule_label: '',
  payment_instructions: '',
  payment_url: '',
  valuation_brackets: [],
};

export function useCatalogAdmin(initialTab?: string) {
  const { data, error: loadError, reload } = useApi<StaffCatalogOut>('/api/permits/admin/catalog', { fallback: 'The permit settings could not be loaded.' });
  // From the first change on, the form keeps what is typed and what it was opened with: the catalog is loaded again beside it.
  const [edit, setEdit] = useState<{ opened: PortalSettings; form: PortalSettings } | null>(null);
  const loadedSettings = data?.settings;
  const settings = edit?.form ?? loadedSettings ?? NO_SETTINGS;
  const setSettings = (change: SetStateAction<PortalSettings>) => setEdit((now) => {
    const kept = now ?? (loadedSettings && { opened: loadedSettings, form: loadedSettings });
    if (!kept) return now; // nothing is typed over settings that are not known yet
    return { ...kept, form: typeof change === 'function' ? change(kept.form) : change };
  });

  const [newTypeName, setNewTypeName] = useState('');
  const [newTypeKind, setNewTypeKind] = useState('construction');
  const [newTypeExpRule, setNewTypeExpRule] = useState('none');
  const [expandSignal, setExpandSignal] = useState<{ open: boolean; v: number } | null>(null);
  const [msg, setMsg] = useState({ text: '', isError: false });
  const showToast = useToast();

  const [typeError, setTypeError] = useState<unknown>(null);
  const [settingsError, setSettingsError] = useState<unknown>(null);
  const saveSettings = async (successText: string) => {
    setSettingsError(null);
    setMsg({ text: '', isError: false });
    try {
      const updated = await api<PortalSettingsOut>('/api/permits/admin/settings', {
        method: 'PUT',
        body: JSON.stringify(settings),
        opened: edit?.opened ?? loadedSettings ?? null,
      });
      if (updated) {
        setEdit({ opened: updated, form: updated });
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

  return { showToast, settingsLoaded: loadedSettings !== undefined, savingSettings, handleSaveSettings, savingBrackets, handleSaveBrackets, settings, setSettings, types: listOf(data?.types), uses: listOf(data?.uses), newTypeName, setNewTypeName, newTypeKind, setNewTypeKind, newTypeExpRule, setNewTypeExpRule, expandSignal, setExpandSignal, msg, setMsg, loadError, reload, typeError, setTypeError, settingsError, setSettingsError, tab, setTab };
}
