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

import React from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import LoadError from '../../core/LoadError.jsx';
import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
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
  const { data, loading, error, reload, change } = useApi<ResidencyRulesOut>('/api/residency/settings', { once: true, fallback: 'The rules could not be loaded' });
  if (loading) return <p className="muted" role="status">Loading…</p>;
  if (!data) return <LoadError message={error} onRetry={reload} />;
  return <RulesForm saved={data} onSaved={(answer) => change(() => answer)} />;
}

function RulesForm({ saved, onSaved }: { saved: ResidencyRulesOut; onSaved: (answer: ResidencyRulesOut) => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { ...saved, owner_years: String(saved.owner_years), renter_years: String(saved.renter_years) },
    send: async (rules) => {
      if (!rules.connections.length) throw new Error('Choose at least one group under Who counts as a resident.');
      return api<ResidencyRulesOut>('/api/residency/settings', {
        method: 'PUT',
        body: JSON.stringify({ ...rules, owner_years: Number(rules.owner_years), renter_years: Number(rules.renter_years) }),
      });
    },
    done: (answer) => {
      onSaved(answer);
      showToast('Rules saved', 'ok');
    },
  });

  const years = (name: 'owner_years' | 'renter_years', label: string) => (
    <Field label={label} required>
      <input type="number" min={1} max={10} {...form.register(name)} />
    </Field>
  );
  return (
    <Form of={form} className="card form-stack">
      <h2>Rules</h2>
      <label className="check">
        <input type="checkbox" {...form.register('enabled')} />
        <span>Residents can ask to have an address verified</span>
      </label>
      <fieldset className="form-section">
        <legend>Who counts as a resident</legend>
        {WHO.map(([id, text]) => (
          <label key={id} className="check">
            <input type="checkbox" value={id} {...form.register('connections')} />
            <span>{text}</span>
          </label>
        ))}
        <label className="check">
          <input type="checkbox" {...form.register('must_live_there')} />
          <span>They must also live there</span>
        </label>
      </fieldset>
      <div className="field-row">
        {years('owner_years', 'Years an approval lasts for owners')}
        {years('renter_years', 'Years an approval lasts for everyone else')}
      </div>
      <p className="field-hint">Who counts applies at once, also to addresses already verified. A change in years applies to new approvals.</p>
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>Save Rules</BusyButton>
      </div>
    </Form>
  );
}
