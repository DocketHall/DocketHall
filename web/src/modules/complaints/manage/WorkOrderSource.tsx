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

import { formatDate } from '../../../core/api.js';
import type { WorkOrder } from '../types.js';

/** A pin's place on OpenStreetMap, or "" for an order with none. */
function mapAddress({ latitude, longitude }: WorkOrder) {
  if (latitude == null || longitude == null) return '';
  return `https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=18/${latitude}/${longitude}`;
}

/** Where a work order is: the address typed, and a link to the pin when there is one. */
export function WorkOrderPlace({ wo }: { wo: WorkOrder }) {
  const map = mapAddress(wo);
  return (
    <>
      <strong>{wo.location || (map ? 'Map pin only' : '—')}</strong>
      {map && (
        <div>
          <a href={map} target="_blank" rel="noreferrer">
            Open Map <span className="sr-only">for {wo.work_order_number} (opens in new tab)</span>
          </a>
        </div>
      )}
    </>
  );
}

/** When a work order came in, and who reported it, if they said. */
export function WorkOrderReporter({ wo }: { wo: WorkOrder }) {
  return (
    <div className="muted small-text">
      {wo.created_at && <>Received {formatDate(wo.created_at)}</>}
      {!wo.reporter_name && !wo.reporter_email && <div>No name or email given</div>}
      {(wo.reporter_name || wo.reporter_email) && (
        <div>
          Reported by {wo.reporter_name}{wo.reporter_name && wo.reporter_email ? ', ' : ''}
          {wo.reporter_email && <a href={`mailto:${wo.reporter_email}`}>{wo.reporter_email}</a>}
        </div>
      )}
    </div>
  );
}
