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
    <div className="u-display-flex u-justify-space-between u-items-center u-wrap-wrap u-gap-60 u-p-p4rem-0">
      <div className="u-display-flex u-gap-100 u-wrap-wrap u-items-center u-fs-86">
        <label className="u-display-inline-flex u-items-center u-gap-35">
          <input type="checkbox" className="u-w-auto" checked={bulkOnlyEmpty} onChange={(e) => setBulkOnlyEmpty(e.target.checked)} />
          <span>Only import sections missing body text</span>
        </label>
        <label className="u-display-inline-flex u-items-center u-gap-35">
          <input type="checkbox" className="u-w-auto" checked={bulkReformat} onChange={(e) => setBulkReformat(e.target.checked)} />
          <span>Split &amp; reformat existing sections</span>
        </label>
      </div>
      <BusyButton type="button" className="btn sm primary" busy={importBusy || !chapters.length} onClick={() => runBulkLinkedImport(null)}>
        Auto-Import All Linked PDFs &amp; Split Sections
      </BusyButton>
    </div>
  );
}
