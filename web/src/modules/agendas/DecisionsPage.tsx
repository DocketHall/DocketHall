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

import React, { useDeferredValue, useState } from 'react';
import { formatDateOnly, hasPermission } from '../../core/api.js';
import CsvLink from '../../core/CsvLink.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import Field from '../../core/Field.jsx';
import { useModuleOn } from '../../core/features.js';
import { listOf } from '../../core/loaded.js';
import LoadError from '../../core/LoadError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import PageHeader from '../../core/PageHeader.jsx';
import SearchForm from '../../core/SearchForm.jsx';
import { SEARCH_LENGTH } from '../../core/searchWords.js';
import Tag from '../../core/Tag.jsx';
import type { UserPayload } from '../../core/types.js';
import { useRows } from '../../core/useApi.js';
import { inWords } from '../../core/words.js';
import type { DecisionOut } from '../../core/apiTypes/index.js';

/** The form for a new approval, with what the minutes say already filled in. */
function approvalAddress(d: DecisionOut) {
  const reference = [d.number || 'Motion', d.agenda_title, d.body].filter(Boolean).join(', ');
  return `/app/spending?${new URLSearchParams({ purpose: d.title, decided_on: d.meeting_date, reference })}`;
}

function DecisionRow({ decision: d, canApprove }: { decision: DecisionOut; canApprove: boolean }) {
  const meeting = `${d.agenda_title}, ${formatDateOnly(d.meeting_date, 'no date')}`;
  return (
    <tr>
      <td>
        {formatDateOnly(d.meeting_date, '—')}
        <div className="muted small-text">{d.body}</div>
        <a href={`/api/agendas/${d.agenda_id}/minutes.pdf`} target="_blank" rel="noreferrer" className="small-text">
          {d.minutes_approved ? 'Minutes' : 'Minutes (Draft)'}{' '}<span className="sr-only">of {meeting} (opens in new tab)</span>
        </a>
      </td>
      <td>
        {d.number && <strong>{d.number} </strong>}{d.title}
        {d.follow_ups.length > 0 && (
          <ul className="small-text" aria-label={`Follow-ups of ${d.title}`}>
            {d.follow_ups.map((f, index) => (
              <li key={index}>
                {f.title} <Tag tone={f.todo_status === 'done' ? 'ok' : 'warn'}>{inWords('todo_status', f.todo_status)}</Tag>{' '}
                <span className="muted">{[f.assigned_to, f.target_date && `due ${formatDateOnly(f.target_date)}`].filter(Boolean).join(', ')}</span>
              </li>
            ))}
          </ul>
        )}
      </td>
      <td>{d.motion || '—'}</td>
      <td>
        {d.minutes_action}{d.minutes_vote && ` (${d.minutes_vote})`}
        {(d.minutes_motion_by || d.minutes_second_by) && (
          <div className="muted small-text">
            {[d.minutes_motion_by && `Moved by ${d.minutes_motion_by}`, d.minutes_second_by && `seconded by ${d.minutes_second_by}`].filter(Boolean).join(', ')}
          </div>
        )}
        {canApprove && <a href={approvalAddress(d)} className="small-text">Add Spending Approval<span className="sr-only"> for {d.title}</span></a>}
      </td>
      <td>{d.votes || <span className="muted">Not recorded by member</span>}</td>
    </tr>
  );
}

/** Every motion with its result, from the minutes of all meetings. */
export default function DecisionsPage({ me }: { me?: UserPayload | null }) {
  const canApprove = useModuleOn('spending') && hasPermission(me, 'spending.manage');
  const [words, setWords] = useState('');
  const [body, setBody] = useState('');
  const [unnamed, setUnnamed] = useState(false);
  const [unfinished, setUnfinished] = useState(false);
  const filters = new URLSearchParams({ q: useDeferredValue(words.trim()), body, unnamed: String(unnamed), unfinished: String(unfinished) }).toString();
  const { data, error, reload } = useRows<DecisionOut>(`/api/agendas/decisions?${filters}`, { fallback: 'The decisions could not be loaded.' });
  const decisions = listOf(data);
  // The boards seen so far, so that the choice does not shrink to the one that is chosen.
  const [boards, setBoards] = useState<string[]>([]);
  const fresh = decisions.map((d) => d.body).filter((name) => name && !boards.includes(name));
  if (fresh.length) setBoards([...new Set([...boards, ...fresh])].sort());

  return (
    <section>
      <PageHeader
        title="Decisions"
        subtitle="Every motion with a recorded result, from the minutes of all meetings."
        actions={<CsvLink className="btn sm" href={`/api/agendas/decisions.csv?${filters}`}>Download Spreadsheet</CsvLink>}
      />
      <div className="card">
        <div className="row row-end">
          <div className="field field-md">
            <label htmlFor="decisions-search">Search</label>
            <SearchForm label="Decisions" resultsId="decisions-results">
              <input
                id="decisions-search" type="search" maxLength={SEARCH_LENGTH} className="grow" placeholder="A vendor, a number, a member…"
                value={words} onChange={(e) => setWords(e.target.value)}
              />
            </SearchForm>
          </div>
          <Field label="Board" className="field-md">
            <select id="decisions-board" value={body} onChange={(e) => setBody(e.target.value)}>
              <option value="">All Boards</option>
              {boards.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
          </Field>
        </div>
        <label className="check-option gap-below">
          <input type="checkbox" className="fit-width" checked={unnamed} onChange={(e) => setUnnamed(e.target.checked)} />
          <span>Only where the vote of each member is not recorded</span>
        </label>
        <label className="check-option gap-below">
          <input type="checkbox" className="fit-width" checked={unfinished} onChange={(e) => setUnfinished(e.target.checked)} />
          <span>Only with a follow-up that is not done</span>
        </label>
        {error && <LoadError message={error} onRetry={reload} />}
        {!data && !error && <LoadingSkeleton variant="table" label="Loading decisions…" />}
        {data && !decisions.length && <EmptyState>No decisions match.</EmptyState>}
        {decisions.length > 0 && (
          <div id="decisions-results" className="scroll-x" role="region" aria-label="Decisions" tabIndex={0}>
            <DataTable aria-label="Decisions">
              <thead><tr><th>Meeting</th><th>Item</th><th>Motion</th><th>Result</th><th>Votes</th></tr></thead>
              <tbody>{decisions.map((d) => <DecisionRow key={`${d.item_id}-${d.motion_id ?? 0}`} decision={d} canApprove={canApprove} />)}</tbody>
            </DataTable>
          </div>
        )}
      </div>
    </section>
  );
}
