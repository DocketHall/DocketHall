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

import type { Dispatch, SetStateAction } from 'react';
import type { PortalSettings, ValuationBracket } from '../detailTypes.js';

export default function BracketRow({ b, idx, setSettings }: {
  b: ValuationBracket; idx: number; setSettings: Dispatch<SetStateAction<PortalSettings>>;
}) {
  const updateRow = (patch: Partial<ValuationBracket>) => setSettings(s => ({
    ...s,
    valuation_brackets: (s.valuation_brackets || []).map((row, i) => (i === idx ? { ...row, ...patch } : row)),
  }));
  return (
    <tr key={idx}>
      <td>
        <input
          type="number"
          min="1"
          step="any"
          aria-label={`Bracket ${idx + 1} max valuation`}
          placeholder="And up"
          value={b.max_valuation ?? ''}
          onChange={(e) => updateRow({ max_valuation: e.target.value === '' ? null : Number(e.target.value) })}
        />
      </td>
      <td>
        <input
          type="number"
          min="0"
          step="0.01"
          aria-label={`Bracket ${idx + 1} base fee`}
          value={b.base_fee ?? 0}
          onChange={(e) => updateRow({ base_fee: Number(e.target.value) || 0 })}
        />
      </td>
      <td>
        <input
          type="number"
          min="0"
          step="any"
          aria-label={`Bracket ${idx + 1} excess over`}
          value={b.excess_over ?? 0}
          onChange={(e) => updateRow({ excess_over: Number(e.target.value) || 0 })}
        />
      </td>
      <td>
        <input
          type="number"
          min="0"
          step="0.01"
          aria-label={`Bracket ${idx + 1} rate per unit`}
          value={b.rate_per_unit ?? 0}
          onChange={(e) => updateRow({ rate_per_unit: Number(e.target.value) || 0 })}
        />
      </td>
      <td>
        <input
          type="number"
          min="1"
          step="any"
          aria-label={`Bracket ${idx + 1} unit size`}
          value={b.unit_size ?? 1000}
          onChange={(e) => updateRow({ unit_size: Math.max(1, Number(e.target.value) || 1000) })}
        />
      </td>
      <td>
        <input
          type="checkbox"
          aria-label={`Bracket ${idx + 1} round up fraction`}
          checked={Boolean(b.round_up_fraction)}
          onChange={(e) => updateRow({ round_up_fraction: e.target.checked })}
        />
      </td>
      <td>
        <button
          type="button"
          className="btn sm danger"
          aria-label={`Remove bracket ${idx + 1}`}
          onClick={() => setSettings(s => ({
            ...s,
            valuation_brackets: (s.valuation_brackets || []).filter((_, i) => i !== idx),
          }))}
        >
          Remove
        </button>
      </td>
    </tr>
  );
}
