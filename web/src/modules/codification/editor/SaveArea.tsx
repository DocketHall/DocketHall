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
import { useWatch } from 'react-hook-form';
import type { SectionForm } from './sectionValues.js';

/** The change summary, the published box, and what the last save or PDF read reported. */
interface SaveAreaProps {
  form: SectionForm;
  changeSummary: string;
  setChangeSummary: (text: string) => void;
  emailSubscribers: boolean;
  setEmailSubscribers: (email: boolean) => void;
  notices: string[];
  warnings: string[];
}

export default function SaveArea({ form, changeSummary, setChangeSummary, emailSubscribers, setEmailSubscribers, notices, warnings }: SaveAreaProps) {
  const published = useWatch({ control: form.control, name: 'is_published' });
  return (
    <>
      <div className="row row-end">
        <div className="field field-main">
          <label htmlFor="sectioneditor-amendment-change-summary-for">Amendment / Change Summary (for revision log)</label>
          <input id="sectioneditor-amendment-change-summary-for" placeholder="e.g. Updated setback table per Ord. 2026-01" name="change_summary" value={changeSummary} onChange={(e) => setChangeSummary(e.target.value)} />
        </div>
        <label className="check-option">
          <input type="checkbox" className="fit-width" {...form.register('is_published')} />
          <span>Published in Public City Code</span>
        </label>
        {published && (
          <label className="check-option">
            <input type="checkbox" className="fit-width" checked={emailSubscribers} onChange={(e) => setEmailSubscribers(e.target.checked)} />
            <span>Email City Code subscribers about this change</span>
          </label>
        )}
      </div>

      {notices.length > 0 && (
        <div role="status" className="box-pad box-warn gap-below">
          <strong>Check the text against the PDF:</strong>
          <ul className="sublist">
            {notices.map((n, i) => <li key={i}>{n}</li>)}
          </ul>
        </div>
      )}
      {warnings.length > 0 && (
        <div role="status" className="box-pad box-warn gap-below">
          <strong>Saved, but check these:</strong>
          <ul className="sublist">
            {warnings.map((w) => <li key={w}>{w}</li>)}
          </ul>
        </div>
      )}
    </>
  );
}
