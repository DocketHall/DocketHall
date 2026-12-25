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
import DataTable from '../../../core/DataTable.jsx';
import FacilityRow from './FacilityRow.jsx';
import type useFacilityFees from './useFacilityFees.jsx';
import type { Facility } from '../types.js';

type FeeTools = ReturnType<typeof useFacilityFees>;

export default function FacilityTable({ facilities, feeErrorProps, feeError, saveFee, load }: FeeTools & {
  facilities: Facility[];
  load: () => Promise<void>;
}) {
  return (
    <div role="region" aria-label="Reservable facilities" tabIndex={0} className="scroll-x">
    <DataTable aria-label="Reservable facilities">
      <thead>
        <tr><th scope="col">Facility</th><th scope="col">Daily Fee</th><th scope="col">Hourly Fee</th><th scope="col">Deposit</th><th scope="col">Capacity</th><th scope="col">Status</th><th scope="col">Actions</th></tr>
      </thead>
      <tbody>
        {facilities.map((fac) => (
          <FacilityRow key={fac.id} fac={fac} feeErrorProps={feeErrorProps} feeError={feeError} saveFee={saveFee} load={load} />
        ))}
      </tbody>
    </DataTable>
    </div>
  );
}
