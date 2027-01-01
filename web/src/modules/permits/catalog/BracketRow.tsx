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

import type { ValuationBracket } from '../detailTypes.js';

export default function BracketRow({ bracket: b, number, onChange, onRemove }: {
  bracket: ValuationBracket; number: number; onChange: (patch: Partial<ValuationBracket>) => void; onRemove: () => void;
}) {
  return (
    <tr>
      <td>
        <input
          type="number"
          min="1"
          step="any"
          aria-label={`Bracket ${number} max valuation`}
          placeholder="And up"
          value={b.max_valuation ?? ''}
          onChange={(e) => onChange({ max_valuation: e.target.value === '' ? null : Number(e.target.value) })}
        />
      </td>
      <td>
        <input
          type="number"
          min="0"
          step="0.01"
          aria-label={`Bracket ${number} base fee`}
          value={b.base_fee ?? 0}
          onChange={(e) => onChange({ base_fee: Number(e.target.value) || 0 })}
        />
      </td>
      <td>
        <input
          type="number"
          min="0"
          step="any"
          aria-label={`Bracket ${number} excess over`}
          value={b.excess_over ?? 0}
          onChange={(e) => onChange({ excess_over: Number(e.target.value) || 0 })}
        />
      </td>
      <td>
        <input
          type="number"
          min="0"
          step="0.01"
          aria-label={`Bracket ${number} rate per unit`}
          value={b.rate_per_unit ?? 0}
          onChange={(e) => onChange({ rate_per_unit: Number(e.target.value) || 0 })}
        />
      </td>
      <td>
        <input
          type="number"
          min="1"
          step="any"
          aria-label={`Bracket ${number} unit size`}
          value={b.unit_size ?? 1000}
          onChange={(e) => onChange({ unit_size: Math.max(1, Number(e.target.value) || 1000) })}
        />
      </td>
      <td>
        <input
          type="checkbox"
          aria-label={`Bracket ${number} round up fraction`}
          checked={Boolean(b.round_up_fraction)}
          onChange={(e) => onChange({ round_up_fraction: e.target.checked })}
        />
      </td>
      <td>
        <button
          type="button"
          className="btn sm danger"
          aria-label={`Remove bracket ${number}`}
          onClick={onRemove}
        >
          Remove
        </button>
      </td>
    </tr>
  );
}
