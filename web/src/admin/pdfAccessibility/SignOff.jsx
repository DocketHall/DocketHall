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
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import { WEB_ONLY_TYPES } from './constants.js';

const CHECKS = [
  ['numbers_dates_checked', 'Numbers, dates, and dollar amounts verified against the source PDF'],
  ['headings_tables_order_checked', 'Headings, lists, and table headers read in the right order'],
  ['alt_text_checked', 'Meaningful images/charts have alt text (or are marked decorative)'],
  ['visual_keyboard_checked', 'Spot-checked visually / with keyboard (optional screen-reader check)'],
];

function Checklist({ checklist, setChecklist }) {
  return (
    <fieldset style={{ display: 'grid', gap: '.3rem', fontSize: '.84rem', marginBottom: '.55rem' }}>
      <legend>What you checked (the first three are required)</legend>
      {CHECKS.map(([key, label]) => (
        <label key={key} style={{ display: 'flex', gap: '.45rem', alignItems: 'center' }}>
          <input type="checkbox" checked={checklist[key]} onChange={(e) => { const { checked } = e.target; setChecklist((c) => ({ ...c, [key]: checked })); }} />
          {label}
        </label>
      ))}
    </fieldset>
  );
}

function Gaps({ gaps, resolvedGaps, setResolvedGaps }) {
  return (
    <fieldset style={{ marginBottom: '.55rem', fontSize: '.84rem' }}>
      <legend>Not converted: confirm you handled each item</legend>
      {gaps.map((g) => (
        <label key={g.id} style={{ display: 'flex', gap: '.45rem', alignItems: 'start' }}>
          <input
            type="checkbox"
            checked={resolvedGaps.includes(g.id)}
            onChange={(e) => { const { checked } = e.target; setResolvedGaps((list) => (checked ? [...list, g.id] : list.filter((x) => x !== g.id))); }}
          />
          {g.message}
        </label>
      ))}
    </fieldset>
  );
}

function Publication({ previewTarget, publication, setPublication, keepReason, setKeepReason }) {
  return (
    <fieldset style={{ marginBottom: '.55rem', fontSize: '.84rem' }}>
      <legend>What residents get</legend>
      {WEB_ONLY_TYPES.includes(previewTarget.source_type) && (
        <label style={{ display: 'flex', gap: '.45rem', alignItems: 'start' }}>
          <input type="radio" name="publication" checked={publication === 'web_only'} onChange={() => setPublication('web_only')} />
          Publish as a web page and retire the PDF (recommended). Staff keep the PDF and give it on request.
        </label>
      )}
      <label style={{ display: 'flex', gap: '.45rem', alignItems: 'start' }}>
        <input type="radio" name="publication" checked={publication === 'alongside'} onChange={() => setPublication('alongside')} />
        Keep both public
      </label>
      {publication === 'alongside' && (
        <div className="field">
          <label htmlFor="pdf-keep-reason">Technical or legal reason the PDF cannot be fixed or retired<RequiredMark /></label>
          <textarea id="pdf-keep-reason" name="keep_pdf_reason" rows={2} value={keepReason} onChange={(e) => setKeepReason(e.target.value)} />
        </div>
      )}
    </fieldset>
  );
}

/** The person's checks and publishing choice, needed before a version is approved. */
export default function SignOff(props) {
  const { companion, checklist, setChecklist, checklistReady, resolvedGaps, publication, keepReason, approveError, companionBusy, approveCompanion } = props;
  const blocked = !checklistReady
    || (companion.gaps || []).some((g) => !resolvedGaps.includes(g.id))
    || (publication === 'alongside' && keepReason.trim().length < 8);
  return (
    <div style={{ marginTop: '.75rem', padding: '.7rem .85rem', borderRadius: '8px', border: '1px solid var(--cd-slate-200)', background: 'var(--cd-slate-50)' }}>
      <strong style={{ display: 'block', fontSize: '.88rem', marginBottom: '.4rem' }}>
        Check it yourself before publishing
      </strong>
      <Checklist checklist={checklist} setChecklist={setChecklist} />
      {companion.gaps?.length > 0 && <Gaps {...props} gaps={companion.gaps} />}
      <Publication {...props} />
      <FormError error={approveError} fields={{ keep_pdf_reason: 'pdf-keep-reason' }} />
      <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
        <label className="labelled-field">
          <span>Optional reviewer note</span>
          <input
            type="text"
            aria-label="Optional reviewer note"
            placeholder="Optional reviewer note"
            value={checklist.review_note}
            onChange={(e) => { const { value } = e.target; setChecklist((c) => ({ ...c, review_note: value })); }}
            style={{ flex: '1 1 220px', fontSize: '.84rem' }}
          />
        </label>
        <BusyButton
          className="btn sm primary"
          busy={companionBusy}
          unavailable={blocked}
          onClick={approveCompanion}
        >
          Approve &amp; Publish
        </BusyButton>
      </div>
    </div>
  );
}
