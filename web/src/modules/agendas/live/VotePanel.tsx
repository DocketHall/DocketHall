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
import FormError from '../../../core/FormError.jsx';
import LoadError from '../../../core/LoadError.jsx';
import VoteNeededField from '../minutes/VoteNeededField.jsx';
import RollCallVotes from './RollCallVotes.jsx';
import type { ComponentProps, ReactNode } from 'react';

interface OwnProps extends ComponentProps<typeof RollCallVotes> {
  roster: string[];
  rosterErr: string;
  loadRoster: () => void;
  saveError: Error | null;
  saving: boolean;
  saveCurrentItem: (advanceNext: boolean) => void;
  hasNext: boolean;
  unsaved: boolean;
  /** The forms for the other motions on the item. */
  children?: ReactNode;
}

/** Motion, second, roll call and notes for the current item. */
export default function VotePanel({
  values, setValues, roster, rosterErr, loadRoster, rollCall, saveError, saving, saveCurrentItem,
  hasNext, unsaved, attendance, children,
}: OwnProps) {
  return (
    <div className="card flush-bottom field-lg">
      <h3 className="flush-top">Live Motion &amp; Roll-Call Vote</h3>
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="livemeetingtab-action-outcome">Action / Outcome</label>
          <input id="livemeetingtab-action-outcome" name="minutes_action" list="minutes-action-datalist" placeholder="e.g. Approved" value={values.minutes_action} onChange={(e) => setValues({ minutes_action: e.target.value })} />
        </div>
        <div className="field field-sm">
          <label htmlFor="livemeetingtab-vote-tally">Vote Tally</label>
          <input id="livemeetingtab-vote-tally" name="minutes_vote" placeholder="e.g. 5-0" value={values.minutes_vote} onChange={(e) => setValues({ minutes_vote: e.target.value })} />
        </div>
        <VoteNeededField
          name="minutes_vote_needed"
          value={values.minutes_vote_needed}
          onChange={(e) => setValues({ minutes_vote_needed: e.target.value as typeof values.minutes_vote_needed })} // an option of the list
        />
      </div>
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="livemeetingtab-motion-by">Motion By</label>
          <input id="livemeetingtab-motion-by" name="minutes_motion_by"
            list="live-roster-datalist"
            placeholder="Councilmember…"
            value={values.minutes_motion_by}
            onChange={(e) => setValues({ minutes_motion_by: e.target.value })}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="livemeetingtab-second-by">Second By</label>
          <input id="livemeetingtab-second-by" name="minutes_second_by"
            list="live-roster-datalist"
            placeholder="Councilmember…"
            value={values.minutes_second_by}
            onChange={(e) => setValues({ minutes_second_by: e.target.value })}
          />
        </div>
        <datalist id="live-roster-datalist">
          {roster.map((m) => <option key={m} value={m} />)}
        </datalist>
      </div>

      {rosterErr && <LoadError message={`Council roster: ${rosterErr}`} onRetry={loadRoster} />}
      <RollCallVotes rollCall={rollCall} values={values} setValues={setValues} attendance={attendance} />

      <div className="field gap-below">
        <label htmlFor="livemeetingtab-item-discussion-minutes-note">Item Discussion / Minutes Notes</label>
        <textarea id="livemeetingtab-item-discussion-minutes-note" name="minutes_notes" rows={2} value={values.minutes_notes} onChange={(e) => setValues({ minutes_notes: e.target.value })} placeholder="Notes for this item…" />
      </div>

      <FormError error={saveError} />
      <div className="actions">
        <BusyButton type="button" className="btn primary" busy={saving} onClick={() => saveCurrentItem(false)}>
          {saving ? 'Saving…' : 'Save Vote & Action'}
        </BusyButton>
        {hasNext && (
          <BusyButton type="button" className="btn" busy={saving} onClick={() => saveCurrentItem(true)}>
            Save &amp; Next Item &rarr;
          </BusyButton>
        )}
        {unsaved && <span className="muted small-text">Unsaved changes</span>}
      </div>
      {children}
    </div>
  );
}
