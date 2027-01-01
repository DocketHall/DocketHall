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
import Field from '../../core/Field.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { WEB_ONLY_TYPES } from './constants.js';
import type { AuditItem, Gap } from './types.js';
import type { SignOffForm } from './useSignOffForm.js';

const CHECKS: ['numbers_dates_checked' | 'headings_tables_order_checked' | 'alt_text_checked' | 'visual_keyboard_checked', string][] = [
  ['numbers_dates_checked', 'Numbers, dates, and dollar amounts verified against the source PDF'],
  ['headings_tables_order_checked', 'Headings, lists, and table headers read in the right order'],
  ['alt_text_checked', 'Meaningful images/charts have alt text (or are marked decorative)'],
  ['visual_keyboard_checked', 'Spot-checked visually / with keyboard (optional screen-reader check)'],
];

interface SignOffProps {
  form: SignOffForm;
  item: AuditItem;
  gaps: Gap[];
  busy: boolean;
}

export default function SignOff({ form, item, gaps, busy }: SignOffProps) {
  const [numbers, headings, altText, publication, reason, resolved] = useWatch({
    control: form.control,
    name: ['numbers_dates_checked', 'headings_tables_order_checked', 'alt_text_checked', 'publication', 'keep_pdf_reason', 'resolved_gaps'],
  });
  const blocked = !(numbers && headings && altText)
    || gaps.some((g) => !resolved.includes(g.id))
    || (publication === 'alongside' && reason.trim().length < 8);
  return (
    <Form of={form} className="surface box-pad gap-above" fields={{ keep_pdf_reason: 'pdf-keep-reason' }}>
      <strong className="subheading flush-top">
        Check it yourself before publishing
      </strong>
      <fieldset className="stack-md small-text gap-below">
        <legend>What you checked (the first three are required)</legend>
        {CHECKS.map(([key, label]) => (
          <label key={key} className="icon-row">
            <input type="checkbox" {...form.register(key)} />
            {label}
          </label>
        ))}
      </fieldset>
      {gaps.length > 0 && (
        <fieldset className="gap-below small-text">
          <legend>Not converted: confirm you handled each item</legend>
          {gaps.map((g) => (
            <label key={g.id} className="check-option align-top">
              <input type="checkbox" value={g.id} {...form.register('resolved_gaps')} />
              {g.message}
            </label>
          ))}
        </fieldset>
      )}
      <fieldset className="gap-below small-text">
        <legend>What residents get</legend>
        {WEB_ONLY_TYPES.includes(item.source_type) && (
          <label className="check-option align-top">
            <input type="radio" value="web_only" {...form.register('publication')} />
            Publish as a web page and retire the PDF (recommended). Staff keep the PDF and give it on request.
          </label>
        )}
        <label className="check-option align-top">
          <input type="radio" value="alongside" {...form.register('publication')} />
          Keep both public
        </label>
        {publication === 'alongside' && (
          <Field label="Technical or legal reason the PDF cannot be fixed or retired" required>
            <textarea id="pdf-keep-reason" rows={2} {...form.register('keep_pdf_reason')} />
          </Field>
        )}
      </fieldset>
      <div className="cluster-center">
        <label className="labelled-field">
          <span>Optional reviewer note</span>
          <input
            type="text"
            aria-label="Optional reviewer note"
            placeholder="Optional reviewer note"
            className="w-full small-text"
            {...form.register('review_note')}
            onKeyDown={(e) => { if (e.key === 'Enter') e.preventDefault(); /* only the button publishes */ }}
          />
        </label>
        <BusyButton type="submit" className="btn sm primary" busy={busy} unavailable={blocked}>
          Approve &amp; Publish
        </BusyButton>
      </div>
    </Form>
  );
}
