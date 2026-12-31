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

import ContractorDocRow from './ContractorDocRow.jsx';
import ContractorDocUpload from './ContractorDocUpload.jsx';
import type { Contractor } from '../detailTypes.js';

export default function ContractorDocs({ c, inputPrefix }: { c: Contractor; inputPrefix: string }) {
  return (
    <div className="stack-sm gap-above-sm">
        {(c.documents || []).map((d) => (
          <ContractorDocRow key={d.id} c={c} d={d} />
        ))}
        <ContractorDocUpload c={c} inputPrefix={inputPrefix} />
      </div>
  );
}
