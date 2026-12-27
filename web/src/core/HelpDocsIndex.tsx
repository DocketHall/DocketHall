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

/* The list beside a help guide: search, audience filter and guides by category. */

import React from 'react';
import LoadError from './LoadError.jsx';
import Tag from './Tag.jsx';
import type { HelpGuide } from './componentTypes.js';

interface HelpDocsIndexProps {
  search: string;
  onSearch: (search: string) => void;
  audienceFilter: string;
  onAudienceFilter: (audience: string) => void;
  /** Those the guides are written for. One that has no guide is not offered. */
  audiences: string[];
  screen: string;
  onShowAll: () => void;
  hasGuides: boolean;
  hasScreenGuides: boolean;
  loadError?: string;
  onRetry: () => void;
  grouped: [string, HelpGuide[]][];
  activeSlug?: string;
  onOpenGuide: (slug: string) => void;
  canManage: boolean;
}
import { AUDIENCE_LABELS } from './HelpDocsAudiences.js';
import HelpFeedbackSummary from './HelpFeedbackSummary.jsx';
import { snippet } from './helpSearch.js';
import { SEARCH_LENGTH } from './searchWords.js';

export default function HelpDocsIndex({
  search,
  onSearch,
  audienceFilter,
  onAudienceFilter,
  audiences,
  screen,
  onShowAll,
  hasGuides,
  hasScreenGuides,
  loadError,
  onRetry,
  grouped,
  activeSlug,
  onOpenGuide,
  canManage,
}: HelpDocsIndexProps) {
  return (
    <div className="card help-index flush-bottom">
      <div className="field gap-below">
        <input
          maxLength={SEARCH_LENGTH}
          aria-label="Search help guides"
          placeholder="Search guides…"
          value={search}
          onChange={(e) => onSearch(e.target.value)}
        />
      </div>
      {audiences.length > 1 && (
        <div className="field gap-below">
          <select aria-label="Filter help topics by audience" value={audienceFilter} onChange={(e) => onAudienceFilter(e.target.value)}>
            <option value="">All Audiences</option>
            {audiences.map((id) => <option key={id} value={id}>{AUDIENCE_LABELS[id] || id}</option>)}
          </select>
        </div>
      )}

      {screen && hasGuides && (
        <p className="muted flush-top">
          {hasScreenGuides ? 'Showing help for the screen you came from. ' : 'No guide covers that screen yet. '}
          <button type="button" className="link-btn" onClick={onShowAll}>Show all guides</button>
        </p>
      )}

      {loadError ? (
        <LoadError what="The guides" message={loadError} onRetry={onRetry} />
      ) : !grouped.length ? (
        <p className="muted flush">No matching guides.</p>
      ) : grouped.map(([cat, list]) => (
        <div key={cat} className="gap-below">
          <h2 className="plain-heading kicker gap-below-sm">
            {cat}
          </h2>
          <div className="stack-sm">
            {list.map((d) => {
              const active = activeSlug === d.slug;
              return (
                <button
                  key={d.slug}
                  type="button"
                  aria-current={active ? 'page' : undefined}
                  onClick={() => onOpenGuide(d.slug)}
                  style={{
                    textAlign: 'left',
                    border: 0,
                    borderRadius: 6,
                    padding: '.45rem .6rem',
                    cursor: 'pointer',
                    background: active ? 'var(--cd-tint)' : 'transparent',
                    color: active ? 'var(--cd-slate-800)' : 'var(--cd-ink)',
                    fontWeight: active ? 600 : 400,
                    fontSize: '.9rem',
                  }}
                >
                  {d.title}
                  {!d.is_published && <Tag tone="warn" className="gap-left">Draft</Tag>}
                  {search.trim() && <span className="muted hint-label">{snippet(d, search)}</span>}
                </button>
              );
            })}
          </div>
        </div>
      ))}
      {canManage && <HelpFeedbackSummary />}
    </div>
  );
}
