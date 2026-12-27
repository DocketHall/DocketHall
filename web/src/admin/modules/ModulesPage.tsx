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

import React, { useCallback, useEffect, useState } from 'react';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import FormError from '../../core/FormError.jsx';
import LoadError from '../../core/LoadError.jsx';
import ModuleRow from './ModuleRow.jsx';
import ModulePresets from './ModulePresets.jsx';
import type { AdminModule, ModuleFeature, ModulePreset } from './types.js';

export default function ModulesPage({ onModulesChanged }: { onModulesChanged?: () => unknown }) {
  const [modules, setModules] = useState<AdminModule[]>([]);
  const [presets, setPresets] = useState<ModulePreset[]>([]);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [busyIds, setBusyIds] = useState(() => new Set<string>());
  const [loadError, setLoadError] = useState('');
  const [busyPreset, setBusyPreset] = useState('');
  const [saveError, setSaveError] = useState<Error | null>(null);
  const showToast = useToast();

  const loadAll = useCallback(async () => {
    const [list, presetList] = await Promise.all([
      api<AdminModule[]>('/api/modules/admin'),
      api<ModulePreset[]>('/api/modules/admin/presets').catch(() => []),
    ]);
    setModules(Array.isArray(list) ? list : []);
    setLoadError('');
    setPresets(Array.isArray(presetList) ? presetList : []);
  }, []);

  const reload = useCallback(
    () => loadAll().catch((e) => setLoadError(e.message || 'Could not load modules.')),
    [loadAll],
  );

  useEffect(() => { reload(); }, [reload]);

  const setBusy = (id: string, busy: boolean) => setBusyIds((prev) => {
    const next = new Set(prev);
    if (busy) next.add(id);
    else next.delete(id);
    return next;
  });

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  const applyModule = (list: AdminModule[], id: string) => {
    const fresh = (Array.isArray(list) ? list : []).find((m) => m.id === id);
    if (fresh) setModules((prev) => prev.map((m) => (m.id === id ? { ...m, enabled: fresh.enabled } : m)));
  };

  const handleToggle = async (mod: AdminModule) => {
    if (mod.enabled && !(await confirmAction({
      title: `Disable ${mod.name}?`,
      message: `${mod.name} disappears from the public site and the staff menu. Its records are kept.`,
      confirmLabel: 'Disable',
      danger: true,
    }))) return;
    setBusy(mod.id, true);
    setSaveError(null);
    try {
      const updated = await api<AdminModule[]>(`/api/modules/admin/${mod.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ enabled: !mod.enabled }),
      });
      applyModule(updated, mod.id);
      showToast(`${mod.name} ${!mod.enabled ? 'enabled' : 'disabled'}`, 'ok');
      await onModulesChanged?.();
    } catch (err) {
      setSaveError(new Error(`${mod.name} was not changed. ${(err as Error).message}`));
    } finally {
      setBusy(mod.id, false);
    }
  };

  const handleFeatureToggle = async (mod: AdminModule, feat: ModuleFeature) => {
    if (feat.enabled && !(await confirmAction({
      title: `Disable ${feat.label}?`,
      message: 'Residents and staff no longer see it. Its records are kept, and you can enable it again.',
      confirmLabel: 'Disable',
      danger: true,
    }))) return;
    const key = `${mod.id}:${feat.key}`;
    setBusy(key, true);
    setSaveError(null);
    try {
      const updated = await api<AdminModule[]>(`/api/modules/admin/${mod.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ features: { [feat.key]: !feat.enabled } }),
      });
      const fresh = (Array.isArray(updated) ? updated : []).find((m) => m.id === mod.id);
      const enabled = fresh?.features?.find((f) => f.key === feat.key)?.enabled ?? !feat.enabled;
      // Only this feature: another toggle may still be saving, and its answer may arrive out of order.
      setModules((prev) => prev.map((m) => (m.id !== mod.id ? m : {
        ...m,
        features: m.features.map((f) => (f.key === feat.key ? { ...f, enabled } : f)),
      })));
      showToast(`${feat.label} ${!feat.enabled ? 'enabled' : 'disabled'}`, 'ok');
      await onModulesChanged?.();
    } catch (err) {
      setSaveError(new Error(`${feat.label} was not changed. ${(err as Error).message}`));
    } finally {
      setBusy(key, false);
    }
  };

  const handleApplyPreset = async (preset: ModulePreset) => {
    if (!(await confirmAction({
      title: `Apply "${preset.label}"?`,
      message: 'This replaces your current choice of modules and capabilities. Modules outside the preset are turned off. No records are deleted.',
      confirmLabel: 'Apply Preset',
    }))) return;
    setBusyPreset(preset.id);
    setSaveError(null);
    try {
      const updated = await api<AdminModule[]>('/api/modules/admin/preset', {
        method: 'POST',
        body: JSON.stringify({ preset: preset.id }),
      });
      setModules(Array.isArray(updated) ? updated : []);
      showToast(`Applied "${preset.label}" profile`, 'ok');
      await onModulesChanged?.();
    } catch (err) {
      setSaveError(new Error(`"${preset.label}" was not applied. ${(err as Error).message}`));
    } finally {
      setBusyPreset('');
    }
  };

  return (
    <section id="section-modules">
      <h1>Manage Modules</h1>
      <FormError error={saveError} />
      {loadError && (
        <LoadError message={loadError} onRetry={reload} />
      )}

      {presets.length > 0 && (
        <ModulePresets presets={presets} busyPreset={busyPreset} handleApplyPreset={handleApplyPreset} />
      )}

      <div className="card">
        <h2>Modules &amp; Sub-Features</h2>
        <p className="muted gap-below flush-top">
          Enable or disable pluggable DocketHall modules, or expand a module to toggle finer-grained capabilities. Disabling a module or feature hides its navigation while preserving database records.
        </p>
        <div role="region" tabIndex={0} aria-label="Modules & Sub-Features" className="scroll-x">
        <table className="responsive-cards" aria-label="Modules & Sub-Features">
          <thead>
            <tr>
              <th scope="col">Module</th>
              <th scope="col">Description</th>
              <th scope="col">Sub-Features</th>
              <th scope="col">Status</th>
              <th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            {modules.map(m => (
              <ModuleRow
                key={m.id}
                m={m}
                isOpen={!!expanded[m.id]}
                busyIds={busyIds}
                onToggleExpanded={() => setExpanded(prev => ({ ...prev, [m.id]: !prev[m.id] }))}
                handleToggle={handleToggle}
                handleFeatureToggle={handleFeatureToggle}
              />
            ))}
          </tbody>
        </table>
        </div>
      </div>
    </section>
  );
}
