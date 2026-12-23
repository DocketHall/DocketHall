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
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';

export default function ModulesPage({ onModulesChanged }) {
  const [modules, setModules] = useState([]);
  const [presets, setPresets] = useState([]);
  const [expanded, setExpanded] = useState({});
  const [busyIds, setBusyIds] = useState(() => new Set());
  const [loadError, setLoadError] = useState('');
  const [busyPreset, setBusyPreset] = useState('');
  const [saveError, setSaveError] = useState(null);
  const showToast = useToast();

  const loadAll = useCallback(async () => {
    const [list, presetList] = await Promise.all([
      api('/api/modules/admin'),
      api('/api/modules/admin/presets').catch(() => []),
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

  const setBusy = (id, busy) => setBusyIds((prev) => {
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

  const applyModule = (list, id) => {
    const fresh = (Array.isArray(list) ? list : []).find((m) => m.id === id);
    if (fresh) setModules((prev) => prev.map((m) => (m.id === id ? { ...m, enabled: fresh.enabled } : m)));
  };

  const handleToggle = async (mod) => {
    if (mod.enabled && !(await confirmAction({
      title: `Disable ${mod.name}?`,
      message: `${mod.name} disappears from the public site and the staff menu. Its records are kept.`,
      confirmLabel: 'Disable',
      danger: true,
    }))) return;
    setBusy(mod.id, true);
    setSaveError(null);
    try {
      const updated = await api(`/api/modules/admin/${mod.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ enabled: !mod.enabled }),
      });
      applyModule(updated, mod.id);
      showToast(`${mod.name} ${!mod.enabled ? 'enabled' : 'disabled'}`, 'ok');
      await onModulesChanged?.();
    } catch (err) {
      setSaveError(new Error(`${mod.name} was not changed. ${err.message}`));
    } finally {
      setBusy(mod.id, false);
    }
  };

  const handleFeatureToggle = async (mod, feat) => {
    const key = `${mod.id}:${feat.key}`;
    setBusy(key, true);
    setSaveError(null);
    try {
      const updated = await api(`/api/modules/admin/${mod.id}`, {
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
      setSaveError(new Error(`${feat.label} was not changed. ${err.message}`));
    } finally {
      setBusy(key, false);
    }
  };

  const handleApplyPreset = async (preset) => {
    if (!(await confirmAction({
      title: `Apply "${preset.label}"?`,
      message: 'This replaces your current choice of modules and capabilities. Modules outside the preset are turned off. No records are deleted.',
      confirmLabel: 'Apply preset',
      danger: true,
    }))) return;
    setBusyPreset(preset.id);
    setSaveError(null);
    try {
      const updated = await api('/api/modules/admin/preset', {
        method: 'POST',
        body: JSON.stringify({ preset: preset.id }),
      });
      setModules(Array.isArray(updated) ? updated : []);
      showToast(`Applied "${preset.label}" profile`, 'ok');
      await onModulesChanged?.();
    } catch (err) {
      setSaveError(new Error(`"${preset.label}" was not applied. ${err.message}`));
    } finally {
      setBusyPreset('');
    }
  };

  return (
    <section id="section-modules">
      <h1>Manage Modules</h1>
      <FormError error={saveError} />
      {loadError && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
          {loadError} <button type="button" className="btn sm" onClick={reload}>Try again</button>
        </div>
      )}

      {presets.length > 0 && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Quick Complexity Presets</h2>
          <p className="muted" style={{ marginTop: 0 }}>
            Start simple and grow over time. Applying a preset configures modules and sub-features in one click without deleting any existing data.
          </p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '.75rem' }}>
            {presets.map(p => (
              <div
                key={p.id}
                style={{
                  border: '1px solid var(--cd-slate-200)',
                  borderRadius: '8px',
                  padding: '.85rem',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  gap: '.6rem',
                }}
              >
                <div>
                  <div style={{ fontWeight: 700, marginBottom: '.25rem' }}>{p.label}</div>
                  <div className="muted" style={{ fontSize: '.84rem', lineHeight: 1.4 }}>{p.description}</div>
                  <div className="muted" style={{ fontSize: '.78rem', marginTop: '.4rem' }}>
                    {p.enabled_modules.length} modules active
                  </div>
                </div>
                <BusyButton
                  type="button"
                  className="btn sm primary"
                  busy={!!busyPreset}
                  onClick={() => handleApplyPreset(p)}
                >
                  {busyPreset === p.id ? 'Applying…' : `Apply ${p.label}`}
                </BusyButton>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card">
        <h2 style={{ marginTop: 0 }}>Modules &amp; Sub-Features</h2>
        <p className="muted" style={{ marginTop: 0 }}>
          Enable or disable pluggable DocketHall modules, or expand a module to toggle finer-grained capabilities. Disabling a module or feature hides its navigation while preserving database records.
        </p>
        <div role="region" tabIndex={0} aria-label="Modules & Sub-Features" style={{ overflowX: 'auto' }}>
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
            {modules.map(m => {
              const feats = Array.isArray(m.features) ? m.features : [];
              const onCount = feats.filter(f => f.enabled).length;
              const isOpen = !!expanded[m.id];
              return (
                <React.Fragment key={m.id}>
                  <tr>
                    <td data-label="Module">
                      <div style={{ display: 'flex', alignItems: 'center', gap: '.6rem' }}>
                        <ServiceIcon id={m.id} size={18} badge />
                        <div>
                          <strong>{m.name}</strong>
                          <div className="muted" style={{ fontSize: '.8rem' }}>{m.id}</div>
                        </div>
                      </div>
                    </td>
                    <td data-label="Description">{m.description}</td>
                    <td data-label="Sub-Features">
                      {feats.length > 0 ? (
                        <button
                          type="button"
                          className="btn sm"
                          aria-expanded={isOpen}
                          aria-label={`${isOpen ? 'Hide' : 'Configure'} ${m.name} capabilities (${onCount} of ${feats.length} on)`}
                          onClick={() => setExpanded(prev => ({ ...prev, [m.id]: !prev[m.id] }))}
                        >
                          {isOpen ? 'Hide' : 'Configure'} ({onCount}/{feats.length})
                        </button>
                      ) : (
                        <span className="muted" style={{ fontSize: '.82rem' }}>Standard</span>
                      )}
                    </td>
                    <td data-label="Status">
                      <span className={`badge ${m.enabled ? 'active' : 'disabled'}`}>
                        {m.enabled ? 'Enabled' : 'Disabled'}
                      </span>
                    </td>
                    <td data-label="Action">
                      <BusyButton
                        type="button"
                        className={`btn sm${m.enabled ? ' danger' : ' primary'}`}
                        aria-label={`${m.enabled ? 'Disable' : 'Enable'} ${m.name}`}
                        busy={busyIds.has(m.id)}
                        onClick={() => handleToggle(m)}
                      >
                        {m.enabled ? 'Disable' : 'Enable'}
                      </BusyButton>
                    </td>
                  </tr>
                  {isOpen && feats.length > 0 && (
                    <tr>
                      <td colSpan={5} style={{ background: 'var(--cd-slate-50)', padding: '.75rem 1rem' }}>
                        <div style={{ fontWeight: 600, fontSize: '.86rem', marginBottom: '.45rem' }}>
                          {m.name} Capabilities {!m.enabled && <span className="muted">(module currently disabled)</span>}
                        </div>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 250px), 1fr))', gap: '.5rem' }}>
                          {feats.map(f => (
                            <label
                              key={f.key}
                              style={{
                                display: 'flex',
                                alignItems: 'flex-start',
                                gap: '.5rem',
                                background: 'var(--cd-white)',
                                border: '1px solid var(--cd-slate-200)',
                                borderRadius: '6px',
                                padding: '.5rem .65rem',
                                cursor: 'pointer',
                              }}
                            >
                              <input
                                type="checkbox"
                                aria-label={f.label}
                                checked={!!f.enabled}
                                disabled={busyIds.has(`${m.id}:${f.key}`)}
                                onChange={() => handleFeatureToggle(m, f)}
                                style={{ width: 'auto', marginTop: '.2rem' }}
                              />
                              <div>
                                <div style={{ fontWeight: 600, fontSize: '.86rem' }}>{f.label}</div>
                                {f.description && (
                                  <div className="muted" style={{ fontSize: '.78rem' }}>{f.description}</div>
                                )}
                              </div>
                            </label>
                          ))}
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
        </div>
      </div>
    </section>
  );
}
