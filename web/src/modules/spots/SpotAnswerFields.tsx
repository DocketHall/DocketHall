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
import Field from '../../core/Field.jsx';
import { announce } from '../../core/announce.js';
import type { ChangeEvent } from 'react';
import type { SpotAnswers, SpotField } from './types.js';

/**
 * The questions a season asks about one spot.
 *
 * `id` is what the server names the answers by. `above` is the spot before this one, whose answers can be copied.
 */
export default function SpotAnswerFields({ id, fields, values = {}, onChange, above = null }: {
  id: number;
  fields: SpotField[];
  values?: SpotAnswers;
  onChange: (values: SpotAnswers) => void;
  above?: { label?: string; values?: SpotAnswers } | null;
}) {
  if (!fields.length) return null;
  return (
    <>
      {above && (
        <div>
          <button type="button" className="btn sm" onClick={() => {
            const filled = Object.values(above.values || {}).some(Boolean);
            if (filled) onChange({ ...above.values });
            announce(filled ? `Copied the answers for ${above.label}` : `There are no answers for ${above.label} to copy yet`);
          }}>Same answers as {above.label}</button>
        </div>
      )}
      <div className="field-row">
        {fields.map((f) => {
          const shared = {
            name: `answers.${id}.${f.key}`,
            value: values[f.key] || '',
            onChange: (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => onChange({ ...values, [f.key]: e.target.value }),
          };
          return (
            <Field label={f.label} key={f.key} required={Boolean(f.required)}>
              {f.type === 'select' ? (
                <select {...shared}>
                  <option value="">Choose…</option>
                  {(f.options ?? []).map((o) => <option key={o} value={o}>{o}</option>)}
                </select>
              ) : (
                <input {...shared} maxLength={128} />
              )}
            </Field>
          );
        })}
      </div>
    </>
  );
}
