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

import React, { useState } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import LoadError from '../../../core/LoadError.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import PageHeader from '../../../core/PageHeader.jsx';
import { api } from '../../../core/api.js';
import { formatDate } from '../../../core/format.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import { useApi } from '../../../core/useApi.js';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import { counted } from '../../../core/words.js';
import type { BrokenLinkOut, CheckedLinkOut, OldContentOut, WebsiteCheckOut } from '../../../core/apiTypes/index.js';

const BASE = '/api/website-check';

/** Runs one action at a time and says what went wrong. */
function useAction() {
  const showToast = useToast();
  const [busy, setBusy] = useState('');
  const run = async (name: string, action: () => Promise<string>) => {
    setBusy(name);
    try {
      showToast(await action(), 'ok');
      await refresh(BASE);
    } catch (err) {
      showToast((err as Error /* api() throws nothing else */).message, 'error');
    } finally {
      setBusy('');
    }
  };
  return { busy, run };
}

function BrokenLinks({ links }: { links: BrokenLinkOut[] }) {
  const { busy, run } = useAction();
  const checkAgain = (url: string) => run(url, async () => {
    const { problem } = await api<CheckedLinkOut>(`${BASE}/links`, { method: 'POST', body: JSON.stringify({ url }) });
    return problem ? `Still broken. ${problem}.` : 'The link did not fail this time';
  });
  return (
    <div className="card">
      <h2>Broken Links ({links.length})</h2>
      {links.length === 0 ? <EmptyState>No broken links found.</EmptyState> : (
        <div role="region" tabIndex={0} aria-label="Broken links" className="scroll-x">
          <DataTable aria-label="Broken links">
            <thead>
              <tr><th scope="col">Link</th><th scope="col">Problem</th><th scope="col">Where It Is</th><th scope="col">Actions</th></tr>
            </thead>
            <tbody>
              {links.map((l) => (
                <tr key={l.url}>
                  <td className="rich-content">{l.url}</td>
                  <td>
                    {l.problem}
                    {l.since && <div className="muted small-text">Since {formatDate(l.since)}</div>}
                  </td>
                  <td>
                    {l.places.map((p) => <div key={p.path}><a href={p.path}>{p.title}</a> <span className="muted small-text">{p.kind}</span></div>)}
                  </td>
                  <td>
                    {l.is_outside && (
                      <BusyButton type="button" className="btn sm" busy={busy === l.url} disabled={Boolean(busy)} aria-label={`Check again: ${l.url}`} onClick={() => checkAgain(l.url)}>
                        Check Again
                      </BusyButton>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}

function OldContent({ items }: { items: OldContentOut[] }) {
  const { busy, run } = useAction();
  const stillRight = (item: OldContentOut) => run(item.content, async () => {
    await api(`${BASE}/reviews`, { method: 'POST', body: JSON.stringify({ content: item.content }) });
    return `${item.title} is off the list for a year`;
  });
  return (
    <div className="card">
      <h2>Not Changed for a Year ({items.length})</h2>
      {items.length === 0 ? <EmptyState>Everything was changed or looked at within a year.</EmptyState> : (
        <div role="region" tabIndex={0} aria-label="Not changed for a year" className="scroll-x">
          <DataTable aria-label="Not changed for a year">
            <thead>
              <tr><th scope="col">Title</th><th scope="col">Kind</th><th scope="col">Last Changed or Looked At</th><th scope="col">Actions</th></tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.content}>
                  <td><a href={item.path}>{item.title}</a></td>
                  <td>{item.kind}</td>
                  <td>{formatDate(item.last_looked_at)}</td>
                  <td>
                    <BusyButton type="button" className="btn sm" busy={busy === item.content} disabled={Boolean(busy)} aria-label={`Still right: ${item.title}`} onClick={() => stillRight(item)}>
                      Still Right
                    </BusyButton>
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}

/** What is broken or old on the public website. */
export default function WebsiteCheckPage() {
  const keepRef = useKeepFocus();
  const { data, error, loading, reload } = useApi<WebsiteCheckOut>(BASE, { fallback: 'The website check could not be loaded' });
  return (
    <section ref={keepRef} className="stack-lg">
      <PageHeader title="Website Check" subtitle="Links that lead nowhere, and pages that may be out of date." />
      {error && <LoadError what="The website check" message={error} onRetry={reload} />}
      {loading && <LoadingSkeleton variant="table" label="Loading the website check…" />}
      {data && (
        <>
          <p className="muted flush">
            The website links to {counted(data.outside_links, 'address', 'addresses')} on other sites. Each is checked once a week.
            {data.not_checked_yet > 0 && ` ${data.not_checked_yet} not checked yet.`}
          </p>
          <BrokenLinks links={data.broken} />
          <OldContent items={data.old} />
        </>
      )}
    </section>
  );
}
