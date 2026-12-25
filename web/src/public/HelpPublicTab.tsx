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

import React, { useEffect, useMemo, useState } from 'react';
import HelpMarkdown from '../core/HelpMarkdown.jsx';
import { searchGuides, snippet } from '../core/helpSearch.js';
import LiveStatus from '../core/LiveStatus.jsx';
import { usePageTitle } from '../core/pageTitle.js';
import { focusElement, useViewFocus } from '../core/useViewFocus.js';
import { countFound, useResultAnnouncement } from '../core/useResultAnnouncement.js';
import HelpFeedback from '../core/HelpFeedback.jsx';
import { useRecordMiss } from '../core/helpFeedback.js';
import { publicRequest } from '../core/publicRequest.js';
import { onLocationChange, pushUrl } from '../core/router.js';
import type { HelpGuide } from '../core/componentTypes.js';

/** A guide anyone may read, from `/api/docs/public`. */
type PublicGuide = Pick<HelpGuide, 'slug' | 'title' | 'body' | 'category' | 'routes'>;

const slugInUrl = () => window.location.pathname.match(/^\/help\/([a-z0-9-]+)/)?.[1] || null;

/** The guides anyone may read, at `/help` and `/help/<guide>`. */
export default function HelpPublicTab() {
  const [guides, setGuides] = useState<PublicGuide[] | null>(null);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [slug, setSlug] = useState(slugInUrl);
  const [opened, setOpened] = useState<{ anchor?: string } | null>(null);

  const load = () => {
    setError('');
    publicRequest('/api/docs/public')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error('The help guides could not be loaded.'))))
      .then(setGuides)
      .catch((e) => setError(e.message));
  };
  useEffect(load, []);

  useEffect(() => {
    return onLocationChange(() => setSlug(slugInUrl()));
  }, []);

  const found = useMemo<PublicGuide[]>(() => searchGuides(guides || [], query), [guides, query]);
  const guide = guides?.find((g) => g.slug === slug) || null;
  const shown = guide?.slug;
  useRecordMiss(query, guides ? found.length : 1);
  useResultAnnouncement(query, guides && query.trim() ? countFound(found.length, 'guide') : null);
  usePageTitle(guide?.title);
  // Opening a guide focuses its title; leaving it, also with Back, returns to the link that opened it.
  const headingRef = useViewFocus(slug, { ready: !slug || Boolean(guide) });

  useEffect(() => {
    if (!shown) return;
    const anchor = opened?.anchor || window.location.hash.slice(1);
    const target = anchor ? document.getElementById(anchor) : null;
    if (target) {
      target.scrollIntoView?.();
      focusElement(target);
    }
  }, [shown, opened]);

  const open = (next: string | null, anchor?: string) => {
    pushUrl(next ? `/help/${next}${anchor ? `#${anchor}` : ''}` : '/help');
    setSlug(next);
    setOpened({ anchor });
  };

  const linkTo = (g: PublicGuide) => (
    <a href={`/help/${g.slug}`} onClick={(e) => { e.preventDefault(); open(g.slug); }}>{g.title}</a>
  );

  if (error) {
    return (
      <div role="alert" className="error-msg">
        {error} <button type="button" className="btn sm" onClick={load}>Try Again</button>
      </div>
    );
  }
  if (!guides) return <LiveStatus className="muted">Loading help…</LiveStatus>;

  if (guide) {
    return (
      <article className="card" id="section-help">
        <p className="help-no-print flush-top">
          <a href="/help" onClick={(e) => { e.preventDefault(); open(null); }}>All help guides</a>
        </p>
        <h2 ref={headingRef} className="flush-top">{guide.title}</h2>
        <button type="button" className="btn sm help-no-print" onClick={() => window.print()}>Print</button>
        <HelpMarkdown body={guide.body} guides={guides} onOpenGuide={open} />
        <HelpFeedback key={guide.slug} slug={guide.slug} />
      </article>
    );
  }

  return (
    <div className="card">
      <LiveStatus>{slug ? 'That guide is not available. It may be for signed-in users.' : ''}</LiveStatus>
      <div className="field">
        <label htmlFor="help-search">Search help</label>
        <input id="help-search" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      {!found.length && <p className="muted">No matching guides. Try fewer words, or contact city hall.</p>}
      <ul className="help-list">
        {found.map((g) => (
          <li key={g.slug}>
            {linkTo(g)}
            {query && <div className="muted">{snippet(g, query)}</div>}
          </li>
        ))}
      </ul>
    </div>
  );
}
