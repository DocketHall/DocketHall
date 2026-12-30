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
import { counted } from '../../../core/words.js';
import { meetingHasCome, meetingIsOver, postByText } from '../postBy.js';
import type { ReactNode } from 'react';
import type { Agenda, Readiness } from '../types.js';

interface Step {
  text: ReactNode;
  /** The stage that the step is done on, and what its button says. Without them there is nothing to press. */
  tab?: string;
  button?: string;
  late?: boolean;
}

function deadline({ post_by: postBy, late, notice_hours: hours }: Readiness) {
  if (!postBy) return null;
  return late
    ? <><strong>The posting deadline has passed:</strong> {postByText(postBy)}. You can still publish, with a reason. </>
    : <><strong>Post by {postByText(postBy)}</strong> to give {hours} hours&rsquo; notice. </>;
}

function draftStep(agenda: Agenda, readiness: Readiness | null): Step {
  const due = readiness && deadline(readiness);
  const late = readiness?.late;
  if (!agenda.items?.length && !agenda.has_uploaded_packet) return { text: <>{due}Add the items for this meeting.</>, tab: 'edit', button: 'Add Items', late };
  const left = readiness?.problems.length || 0;
  return {
    text: <>{due}{left > 0 ? `${counted(left, 'thing')} to fix before publishing.` : 'When all the items are in, check the packet and publish.'}</>,
    tab: 'contents', button: 'Next: Check and Publish', late,
  };
}

function publishedStep(agenda: Agenda): Step {
  if (agenda.cancelled_at) return { text: 'This meeting is cancelled. There is nothing more to do.' };
  if (agenda.minutes_status === 'approved') return { text: 'The minutes are approved. This meeting is finished.' };
  if (meetingHasCome(agenda)) {
    return meetingIsOver(agenda)
      ? { text: 'The meeting is over. Write the minutes.', tab: 'minutes', button: 'Next: Write the Minutes' }
      : { text: 'The meeting is today. Record motions and votes as they happen, or write them down afterward.', tab: 'live', button: 'Next: Run the Meeting' };
  }
  return { text: 'Published. There is nothing to do until the meeting.' };
}

interface NextStepProps {
  agenda: Agenda;
  final: boolean;
  readiness: Readiness | null;
  activeTab: string;
  setTab: (tab: string) => void;
}

/** The one thing to do next with this agenda, so that nobody has to look through the stages and menus for it. */
export default function NextStep({ agenda, final, readiness, activeTab, setTab }: NextStepProps) {
  const { text, tab, button, late } = final ? publishedStep(agenda) : draftStep(agenda, readiness);
  const there = activeTab === tab || (tab === 'live' && activeTab === 'minutes');
  return (
    <div className={`between box-pad gap-below ${late ? 'box-warn' : 'box-info'}`}>
      <p className="flush">{text}</p>
      {tab && !there && <button type="button" className="btn primary" onClick={() => setTab(tab)}>{button}</button>}
    </div>
  );
}
