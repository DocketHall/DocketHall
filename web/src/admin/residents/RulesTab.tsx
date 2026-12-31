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

import React, { useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import LoadError from '../../core/LoadError.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import type { ResidencyRules } from './types.js';
import type { ResidencyRulesOut } from '../../core/apiTypes/index.js';

const WHO = [
  ['owner', 'People who own it'],
  ['renter', 'People who rent it'],
  ['manager', 'Landlords and managers'],
  ['business', 'People with a business there'],
  ['other', 'Anyone else'],
];

/** Whom the city counts as a resident, and for how long. */
export default function RulesTab() {
  const { data, loading, error, reload } = useApi<ResidencyRulesOut>('/api/residency/settings', { once: true, fallback: 'The rules could not be loaded' });
  if (loading) return <p className="muted" role="status">Loading…</p>;
  if (!data) return <LoadError message={error} onRetry={reload} />;
  return <RulesForm saved={data} />;
}

function RulesForm({ saved }: { saved: ResidencyRules }) {
  const showToast = useToast();
  const [rules, setRules] = useState(saved);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<ResidencyRules>) => setRules((r) => ({ ...r, ...patch }));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError(null);
    if (!rules.connections.length) {
      setError(new Error('Choose at least one group under Who counts as a resident.'));
      return;
    }
    setBusy(true);
    try {
      setRules(await api<ResidencyRulesOut>('/api/residency/settings', {
        method: 'PUT',
        body: JSON.stringify({ ...rules, owner_years: Number(rules.owner_years), renter_years: Number(rules.renter_years) }),
      }));
      showToast('Rules saved', 'ok');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const years = (name: 'owner_years' | 'renter_years', label: string) => (
    <Field label={label} required>
      <input type="number" name={name} min={1} max={10} value={rules[name]} onChange={(e) => set({ [name]: e.target.value })} />
    </Field>
  );
  return (
    <form className="card form-stack" onSubmit={save}>
      <h2>Rules</h2>
      <label className="check">
        <input type="checkbox" name="enabled" checked={rules.enabled} onChange={(e) => set({ enabled: e.target.checked })} />
        <span>Residents can ask to have an address verified</span>
      </label>
      <fieldset className="form-section">
        <legend>Who counts as a resident</legend>
        {WHO.map(([id, text]) => (
          <label key={id} className="check">
            <input
              type="checkbox"
              checked={rules.connections.includes(id)}
              onChange={(e) => set({ connections: e.target.checked ? [...rules.connections, id] : rules.connections.filter((c) => c !== id) })}
            />
            <span>{text}</span>
          </label>
        ))}
        <label className="check">
          <input type="checkbox" name="must_live_there" checked={rules.must_live_there} onChange={(e) => set({ must_live_there: e.target.checked })} />
          <span>They must also live there</span>
        </label>
      </fieldset>
      <div className="field-row">
        {years('owner_years', 'Years an approval lasts for owners')}
        {years('renter_years', 'Years an approval lasts for everyone else')}
      </div>
      <p className="field-hint">Who counts applies at once, also to addresses already verified. A change in years applies to new approvals.</p>
      <FormError error={error} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={busy}>Save Rules</BusyButton>
      </div>
    </form>
  );
}
