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

export default function SubmitSection({ form, forSomeoneElse, unavailable, onSaveDraft }) {
  const { acceptedTerms, setAcceptedTerms, submitting, correcting, err } = form;
  return (
    <>
      <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginBottom: '1rem', cursor: 'pointer' }}>
        <input type="checkbox" style={{ width: 'auto' }} checked={acceptedTerms} onChange={(e) => setAcceptedTerms(e.target.checked)} />
        <span>
          {forSomeoneElse
            ? 'The applicant has certified that the information and documents provided are accurate and that all contractors hold valid licenses.'
            : 'I certify that the information and documents provided are accurate and that all contractors hold valid licenses.'}
        </span>
      </label>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.6rem' }}>
        <BusyButton type="submit" className="btn primary" busy={submitting} unavailable={unavailable}>
          {submitting ? 'Submitting…' : correcting ? 'Send Back to City' : 'Submit Permit Application'}
        </BusyButton>
        <BusyButton
          type="button"
          className="btn"
          busy={submitting}
          unavailable={unavailable}
          onClick={onSaveDraft}
        >
          {submitting ? 'Saving…' : correcting ? 'Save for Later' : 'Save Draft'}
        </BusyButton>
      </div>
      {err && <div className="error-msg" role="alert">{err}</div>}
    </>
  );
}
