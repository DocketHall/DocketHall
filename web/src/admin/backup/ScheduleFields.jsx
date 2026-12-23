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

export default function ScheduleFields({ policy, setPolicy }) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '.65rem' }}>
      <div>
        <label htmlFor="bk-sched-freq" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Schedule Frequency</label>
        <select
          id="bk-sched-freq"
          value={policy.schedule_frequency}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, schedule_frequency: value })); }}
        >
          <option value="daily">Daily</option>
          <option value="weekly">Weekly</option>
        </select>
      </div>
      <div>
        <label htmlFor="bk-target-type" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Destination</label>
        <select
          id="bk-target-type"
          value={policy.target_type}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, target_type: value })); }}
        >
          <option value="local_s3">Local SeaweedFS Object Bucket</option>
          <option value="s3_compatible">External S3-Compatible Endpoint</option>
        </select>
      </div>
      <div>
        <label htmlFor="bk-s3-prefix" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Object Prefix</label>
        <input
          id="bk-s3-prefix"
          value={policy.s3_prefix}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, s3_prefix: value })); }}
        />
      </div>
      <div>
        <label htmlFor="bk-retain-cnt" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Snapshots to Retain</label>
        <input
          id="bk-retain-cnt"
          type="number"
          min={1}
          max={3650}
          value={policy.retain_backups_count}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, retain_backups_count: value })); }}
        />
      </div>
    </div>
  );
}
