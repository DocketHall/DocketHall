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
import type { OffsiteForm } from './useOffsiteForm.js';

export default function ScheduleFields({ form }: { form: OffsiteForm }) {
  return (
    <div className="card-grid">
      <div>
        <label htmlFor="bk-sched-freq" className="muted hint-label">Schedule Frequency</label>
        <select
          id="bk-sched-freq"
          {...form.register('schedule_frequency')}
        >
          <option value="daily">Daily</option>
          <option value="weekly">Weekly</option>
        </select>
      </div>
      <div>
        <label htmlFor="bk-target-type" className="muted hint-label">Destination</label>
        <select
          id="bk-target-type"
          {...form.register('target_type')}
        >
          <option value="local_s3">Local SeaweedFS Object Bucket</option>
          <option value="s3_compatible">External S3-Compatible Endpoint</option>
        </select>
      </div>
      <div>
        <label htmlFor="bk-s3-prefix" className="muted hint-label">Object Prefix</label>
        <input
          id="bk-s3-prefix"
          {...form.register('s3_prefix')}
        />
      </div>
      <div>
        <label htmlFor="bk-retain-cnt" className="muted hint-label">Snapshots to Retain</label>
        <input
          id="bk-retain-cnt"
          type="number"
          min={1}
          max={3650}
          {...form.register('retain_backups_count')}
        />
      </div>
    </div>
  );
}
