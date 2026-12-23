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

import React, { useEffect, useMemo, useRef, useState } from 'react';
import HelpMarkdown from '../core/HelpMarkdown.jsx';
import { searchGuides, snippet } from '../core/helpSearch.js';
import { focusElement } from '../core/useViewFocus.js';
import HelpFeedback from '../core/HelpFeedback.jsx';
import { useRecordMiss } from '../core/helpFeedback.js';
import { publicRequest } from '../core/publicRequest.js';

const slugInUrl = () => window.location.pathname.match(/^\/help\/([a-z0-9-]+)/)?.[1] || null;

/** The guides anyone may read, at `/help` and `/help/<guide>`. */
export default function HelpPublicTab() {
  const [guides, setGuides] = useState(null);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [slug, setSlug] = useState(slugInUrl);
  const [opened, setOpened] = useState(null);
  const headingRef = useRef(null);

  const load = () => {
    setError('');
    publicRequest('/api/docs/public')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error('The help guides could not be loaded.'))))
      .then(setGuides)
      .catch((e) => setError(e.message));
  };
  useEffect(load, []);

  useEffect(() => {
    const onPop = () => setSlug(slugInUrl());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  const found = useMemo(() => searchGuides(guides || [], query), [guides, query]);
  const guide = guides?.find((g) => g.slug === slug) || null;
  const shown = guide?.slug;
  useRecordMiss(query, guides ? found.length : 1);

  useEffect(() => {
    if (!shown) return;
    const anchor = opened?.anchor || window.location.hash.slice(1);
    const target = anchor ? document.getElementById(anchor) : null;
    if (target) {
      target.scrollIntoView?.();
      focusElement(target);
    } else if (opened) {
      focusElement(headingRef.current);
    }
  }, [shown, opened]);

  const open = (next, anchor) => {
    window.history.pushState(null, '', next ? `/help/${next}${anchor ? `#${anchor}` : ''}` : '/help');
    setSlug(next);
    setOpened({ anchor });
  };

  const linkTo = (g) => (
    <a href={`/help/${g.slug}`} onClick={(e) => { e.preventDefault(); open(g.slug); }}>{g.title}</a>
  );

  if (error) {
    return (
      <div role="alert" className="error-msg">
        {error} <button type="button" className="btn sm" onClick={load}>Try Again</button>
      </div>
    );
  }
  if (!guides) return <p role="status" className="muted">Loading help…</p>;

  if (guide) {
    return (
      <article className="card" id="section-help">
        <p className="help-no-print" style={{ marginTop: 0 }}>
          <a href="/help" onClick={(e) => { e.preventDefault(); open(null); }}>All help guides</a>
        </p>
        <h2 ref={headingRef} style={{ marginTop: 0 }}>{guide.title}</h2>
        <button type="button" className="btn sm help-no-print" onClick={() => window.print()}>Print</button>
        <HelpMarkdown body={guide.body} onOpenGuide={open} />
        <HelpFeedback key={guide.slug} slug={guide.slug} />
      </article>
    );
  }

  return (
    <div className="card">
      {slug && <p role="status">That guide is not available. It may be for signed-in users.</p>}
      <div className="field">
        <label htmlFor="help-search">Search help</label>
        <input id="help-search" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      <p className="sr-only" role="status">{query ? `${found.length} guides found` : ''}</p>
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
