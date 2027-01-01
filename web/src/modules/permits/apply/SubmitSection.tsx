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

import BusyButton from '../../../core/BusyButton.jsx';

/** The end of the form. Nothing is sent from here: the next page shows the answers first. */
export default function SubmitSection({ busy, correcting, unavailable, canSaveDraft, onSaveDraft }: {
  busy: boolean; correcting: boolean; unavailable?: boolean; canSaveDraft: boolean; onSaveDraft: () => void;
}) {
  return (
    <div className="form-actions">
      <BusyButton type="submit" className="btn primary" busy={busy} unavailable={unavailable}>
        Check Your Answers
      </BusyButton>
      {canSaveDraft && (
        <BusyButton type="button" className="btn" busy={busy} unavailable={unavailable} onClick={onSaveDraft}>
          {busy ? 'Saving…' : correcting ? 'Save for Later' : 'Save Draft'}
        </BusyButton>
      )}
    </div>
  );
}
