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
import BusyButton from '../../../core/BusyButton.jsx';

export default function LinkedSyncTab({ sync, importBusy, chapters }) {
  const { bulkOnlyEmpty, setBulkOnlyEmpty, bulkReformat, setBulkReformat, runBulkLinkedImport } = sync;
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.6rem', padding: '.4rem 0' }}>
      <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', alignItems: 'center', fontSize: '.86rem' }}>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
          <input type="checkbox" style={{ width: 'auto' }} checked={bulkOnlyEmpty} onChange={(e) => setBulkOnlyEmpty(e.target.checked)} />
          <span>Only import sections missing body text</span>
        </label>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
          <input type="checkbox" style={{ width: 'auto' }} checked={bulkReformat} onChange={(e) => setBulkReformat(e.target.checked)} />
          <span>Split &amp; reformat existing sections</span>
        </label>
      </div>
      <BusyButton type="button" className="btn sm primary" busy={importBusy || !chapters.length} onClick={() => runBulkLinkedImport(null)}>
        Auto-Import All Linked PDFs &amp; Split Sections
      </BusyButton>
    </div>
  );
}
