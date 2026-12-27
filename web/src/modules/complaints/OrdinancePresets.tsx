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
import LoadError from '../../core/LoadError.jsx';
import type { useOrdinancePresets } from './useOrdinancePresets.js';

/** The city's ordinances, offered by the input whose `list` is `id`. Until they load it is a list of common ones. */
export default function OrdinancePresets({ id, ordinances }: { id: string; ordinances: ReturnType<typeof useOrdinancePresets> }) {
  return (
    <>
      <datalist id={id}>
        {ordinances.presets.map((o) => <option key={o} value={o} />)}
      </datalist>
      {ordinances.loadError && <LoadError what="The city's list of ordinances" onRetry={ordinances.reload}>You can also type one.</LoadError>}
    </>
  );
}
