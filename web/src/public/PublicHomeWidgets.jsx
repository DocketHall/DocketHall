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


import React, { useEffect, useState, useRef } from 'react';
import { announce } from '../core/announce.js';
import BusyButton from '../core/BusyButton.jsx';
import { formatApiError, formatDate } from '../core/api.js';
import { loadKnownContact, saveKnownContact } from '../core/contactPrefill.js';
import RichTextContent from '../core/RichTextContent.jsx';
import { isExternalHttpUrl, safeHttpUrl } from '../core/safeUrl.js';
import ServiceIcon from '../core/ServiceIcon.jsx';
import { publicData, publicRequest } from '../core/publicRequest.js';

export function GlobalSearchBar({ onSelectTab, heroMode = false }) {
  const [q, setQ] = useState('');
  const [results, setResults] = useState(null);
  const [busy, setBusy] = useState(false);
  const [hint, setHint] = useState('');
  const inputRef = useRef(null);

  const runSearch = async (e) => {
    e.preventDefault();
    if (busy) return;
    const term = q.trim();
    if (term.length < 2) {
      setResults(null);
      setHint('Enter at least 2 characters to search.');
      return;
    }
    setHint('');
    setBusy(true);
    try {
      const r = await publicRequest(`/api/public/search?q=${encodeURIComponent(term)}`);
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(formatApiError(d, 'Please try again in a moment.'));
      const found = Array.isArray(d.results) ? d.results : [];
      setResults(found);
      announce(`${found.length} search result${found.length === 1 ? '' : 's'}`);
    } catch (err) {
      setResults(null);
      setHint(`Search is not available right now: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={[heroMode ? '' : 'card', 'u-margin-bottom-0'].filter(Boolean).join(' ')}>
      <form onSubmit={runSearch} className={heroMode ? 'hero-search' : 'row'} style={heroMode ? undefined : { alignItems: 'center', gap: '.5rem' }}>
        <div className="u-position-relative u-flex-1-1-180px u-min-width-min-200px-100pct u-max-width-100pct u-display-flex u-align-items-center">
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            width="16"
            height="16"
            fill="none"
            stroke="#64748b"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="u-position-absolute u-left-0p7rem u-pointer-events-none"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="M21 21l-4.35-4.35" />
          </svg>
          <input
            ref={inputRef}
            type="search"
            aria-label="Search all public services"
            placeholder="Search everything: agendas, City Code, permits, trash, directory, notices…"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              if (hint) setHint('');
              if (!e.target.value.trim()) setResults(null);
            }}
            className="u-width-100pct u-padding-left-2p15rem"
          />
        </div>
        <BusyButton type="submit" className="btn primary" busy={busy} style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            width="14"
            height="14"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="M21 21l-4.35-4.35" />
          </svg>
          <span>{busy ? 'Searching…' : 'Search'}</span>
        </BusyButton>
        {results !== null && (
          <button type="button" className="btn" onClick={() => { setQ(''); setResults(null); setHint(''); inputRef.current?.focus(); }}>
            Clear
          </button>
        )}
      </form>
      {/* Mounted before the text so that screen readers pick up changes. */}
      <div role="status">
        {hint && (
          <p className="u-margin-0p45rem-0-0 u-font-size-0p84rem" style={{ color: heroMode ? 'var(--c-white)' : 'var(--c-slate-600)' }}>
            {hint}
          </p>
        )}
      </div>

      {Array.isArray(results) && (
        <div
          className={[heroMode ? 'card' : '', 'u-margin-top-0p75rem u-padding-top-0p65rem u-text-align-left u-color-slate-900'].filter(Boolean).join(' ')}
          style={{ borderTop: heroMode ? undefined : '1px solid var(--c-slate-200)' }}
        >
          {results.length === 0 ? (
            <p className="muted u-margin-0">No matching public items found for &ldquo;{q}&rdquo;.</p>
          ) : (
            <div className="u-display-flex u-flex-direction-column u-gap-0p4rem u-max-height-340px u-overflow-y-auto">
              {results.map((item, idx) => (
                <button
                  key={`${item.module_id}-${idx}`}
                  type="button"
                  onClick={() => {
                    if (item.href && isExternalHttpUrl(item.href)) {
                      window.open(safeHttpUrl(item.href), '_blank', 'noreferrer');
                    } else {
                      onSelectTab(item.tab, item.slug || '');
                    }
                  }}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '.75rem',
                    width: '100%',
                    textAlign: 'left',
                    padding: '.5rem .65rem',
                    borderRadius: 6,
                    border: '1px solid var(--cd-border-interactive, #64748b)',
                    background: 'var(--c-slate-50)',
                    cursor: 'pointer',
                  }}
                >
                  <div className="u-display-flex u-align-items-center u-gap-0p6rem u-min-width-0">
                    <ServiceIcon id={item.module_id} size={16} badge />
                    <div className="u-min-width-0">
                      <div className="u-font-weight-600 u-font-size-0p92rem u-color-slate-900">{item.title}</div>
                      {item.subtitle && <div className="muted u-font-size-0p8rem u-overflow-hidden u-text-overflow-ellipsis u-white-space-nowrap">{item.subtitle}</div>}
                    </div>
                  </div>
                  <span className="badge neutral u-flex-shrink-0">{item.module_label}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}


export function TransparencySnapshotBar({ onSelectTab }) {
  const [metrics, setMetrics] = useState([]);
  useEffect(() => {
    publicData('/api/public/transparency', { metrics: [] })
      .then((d) => setMetrics(Array.isArray(d.metrics) ? d.metrics : []))
      .catch(() => {});
  }, []);
  if (!metrics.length) return null;
  return (
    <div className="card u-margin-bottom-0">
      <div className="between card-band u-flex-wrap-wrap u-gap-0p5rem">
        <div>
          <h2 className="u-margin-0 u-font-size-0p95rem u-display-inline">City Transparency Snapshot</h2>
          <span className="muted u-font-size-0p8rem u-margin-left-0p5rem">Live public counts (YTD &amp; upcoming)</span>
        </div>
        <button type="button" className="btn sm" onClick={() => onSelectTab('transparency')}>
          Full Performance Dashboard <span aria-hidden="true">→</span>
        </button>
      </div>
      <div className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-min-100pct-150px-1fr u-gap-0p6rem">
        {metrics.map((m) => (
          <button
            key={m.label}
            type="button"
            onClick={() => onSelectTab(m.tab)}
            style={{
              textAlign: 'left',
              padding: '.6rem .75rem',
              borderRadius: 8,
              border: '1px solid var(--cd-border-interactive, #64748b)',
              background: 'var(--c-slate-50)',
              cursor: 'pointer',
            }}
          >
            <div className="u-font-size-1p35rem u-font-weight-700 u-color-primary">{m.value}</div>
            <div className="muted u-font-size-0p78rem">{m.label}</div>
          </button>
        ))}
      </div>
    </div>
  );
}

export function NotifyMeCard({ t = (k) => k }) {
  const initialContact = loadKnownContact();
  const [topics, setTopics] = useState([]);
  const [selected, setSelected] = useState([]);
  const [email, setEmail] = useState(initialContact.email);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ text: '', isError: false });

  useEffect(() => {
    publicData('/api/subscriptions/topics', { topics: [] })
      .then((d) => {
        const list = Array.isArray(d.topics) ? d.topics : [];
        setTopics(list);
        setSelected(list.map((t) => t.id));
      })
      .catch(() => {});
  }, []);

  if (!topics.length) return null;

  function toggleTopic(id) {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  async function handleSubscribe(e) {
    e.preventDefault();
    setMsg({ text: '', isError: false });
    if (!selected.length) {
      setMsg({ text: 'Please select at least one alert topic.', isError: true });
      return;
    }
    setBusy(true);
    try {
      const r = await publicRequest('/api/subscriptions/subscribe', {
        method: 'POST',
        json: { email: email.trim(), topics: selected },
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(formatApiError(data, 'Subscription failed'));
      saveKnownContact({ email });
      const sent = data.email_sent !== false;
      setMsg({ text: data.message || 'Subscribed to alerts.', isError: !sent });
      if (sent) setEmail('');
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <div className="card-band u-display-flex u-align-items-center u-gap-0p65rem">
        <ServiceIcon id="alerts" size={20} badge />
        <h2 className="u-font-size-1p1rem">{t('Public Email Alerts')}</h2>
      </div>
      <div className="u-display-flex u-justify-content-space-between u-align-items-flex-start u-flex-wrap-wrap u-gap-1rem">
        <div className="u-flex-1 u-min-width-min-100pct-260px">
          <p className="muted u-margin-0-0-0p75rem u-font-size-0p9rem">
            {t('Subscribe to receive automatic email alerts whenever new city agendas, code updates, notices, or public records are published.')}
          </p>
          <fieldset className="u-border-0 u-padding-0 u-margin-0-0-0p75rem">
            <legend className="sr-only">{t('Alert topics')}</legend>
            <div className="u-display-flex u-flex-wrap-wrap u-gap-0p5rem-1p25rem">
              {topics.map((tp) => (
                <label key={tp.id} className="u-display-inline-flex u-align-items-center u-gap-0p4rem u-min-height-24px u-padding-2px-0 u-font-size-0p9rem u-cursor-pointer">
                  <input
                    type="checkbox"
                    className="u-width-auto"
                    checked={selected.includes(tp.id)}
                    onChange={() => toggleTopic(tp.id)}
                  />
                  <span>{tp.label}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <form onSubmit={handleSubscribe} className="u-display-flex u-flex-wrap-wrap u-gap-0p5rem u-align-items-flex-end u-max-width-680px">
            <div className="field u-flex-1 u-min-width-min-100pct-200px">
              <label htmlFor="notify-me-email">{t('Email address')} *</label>
              <input
                id="notify-me-email"
                type="email"
                autoComplete="email"
                required
                placeholder={t('Enter your email address…')}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <BusyButton type="submit" className="btn primary" busy={busy}>
              {busy ? t('Subscribing…') : t('Subscribe')}
            </BusyButton>
          </form>
          {msg.text && (
            <div className={[msg.isError ? 'error-msg' : 'ok-msg', 'u-margin-top-0p6rem'].filter(Boolean).join(' ')} role={msg.isError ? 'alert' : 'status'}>
              {msg.text}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}


export function LatestBlogPreviewCard({ enabled, limit = 3, styleMode = 'cards', heading = '', onOpenPost, onViewAll }) {
  const [posts, setPosts] = useState([]);
  const safeLimit = Math.max(1, Math.min(20, Number(limit) || 3));

  useEffect(() => {
    if (!enabled) {
      setPosts([]);
      return;
    }
    publicData(`/api/blog/public?home_only=true&limit=${safeLimit}`, { posts: [] })
      .then((d) => setPosts(Array.isArray(d?.posts) ? d.posts : []))
      .catch(() => setPosts([]));
  }, [enabled, safeLimit]);

  if (!enabled || posts.length === 0) return null;
  const sectionTitle = (heading || '').trim() || 'Latest from the Blog';

  return (
    <div className="card u-margin-bottom-0">
      <div className="between card-band">
        <h2 className="u-margin-0 u-display-flex u-align-items-center u-gap-10px">
          <ServiceIcon id="blog" size={18} badge />
          <span>{sectionTitle}</span>
        </h2>
        <div className="actions">
          <a href="/api/blog/rss.xml" target="_blank" rel="noreferrer" className="btn sm">RSS<span className="sr-only"> (opens in new tab)</span></a>
          <button type="button" className="btn sm" onClick={onViewAll}>View All Blog Posts <span aria-hidden="true">→</span></button>
        </div>
      </div>
      {styleMode === 'full' ? (
        <div className="u-display-flex u-flex-direction-column u-gap-1rem">
          {posts.map((p) => (
            <article
              key={p.id}
              className="u-border-1px-solid-slate-200 u-border-radius-8px u-padding-1rem-1p15rem u-background-slate-50"
            >
              {p.has_image && (
                <img
                  src={`${p.image_url}?v=${p.updated_at || ''}`}
                  alt={p.image_alt || ''}
                  aria-hidden={p.image_alt ? undefined : 'true'}
                  className="blog-cover-img"
                />
              )}
              <div className="u-display-flex u-gap-0p4rem u-flex-wrap-wrap u-align-items-center u-margin-bottom-0p35rem">
                <span className="badge neutral">{p.category_name}</span>
                {p.is_featured && (
                  <span className="badge neutral">Featured</span>
                )}
                <span className="muted u-font-size-0p82rem">
                  {formatDate(p.publish_at)}
                  {p.author_name ? ` · By ${p.author_name}` : ''}
                </span>
              </div>
              <h3 className="u-margin-0-0-0p45rem u-font-size-1p22rem">
                <a
                  href={`/blog/${encodeURIComponent(p.slug)}`}
                  onClick={(e) => {
                    e.preventDefault();
                    onOpenPost(p.slug);
                  }}
                  className="u-color-slate-900 u-text-decoration-none"
                >
                  {p.title}
                </a>
              </h3>
              {p.lead_in && (
                <p className="muted u-margin-0-0-0p65rem u-font-size-0p96rem u-line-height-1p5">{p.lead_in}</p>
              )}
              <RichTextContent text={p.body} />
              <div
                className="between u-margin-top-0p85rem u-padding-top-0p6rem u-border-top-1px-solid-slate-200 u-gap-0p5rem"
              >
                <div className="u-display-flex u-gap-0p3rem u-flex-wrap-wrap u-align-items-center">
                  {Array.isArray(p.tags) && p.tags.map((t) => (
                    <span key={t} className="badge neutral u-font-size-0p74rem">#{t}</span>
                  ))}
                  {p.effective_comment_policy !== 'disabled' && (
                    <span className="muted u-font-size-0p82rem">
                      {p.approved_comment_count} comment{p.approved_comment_count === 1 ? '' : 's'}
                    </span>
                  )}
                </div>
                <button
                  type="button"
                  className="btn sm"
                  aria-label={`Open Post & Comments: ${p.title}`}
                  onClick={() => onOpenPost(p.slug)}
                >
                  Open Post &amp; Comments <span aria-hidden="true">→</span>
                </button>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-min-100pct-240px-1fr u-gap-0p75rem">
          {posts.map((p) => (
            <article
              key={p.id}
              className="u-position-relative u-border-1px-solid-slate-200 u-border-radius-8px u-padding-0p75rem-0p9rem u-background-slate-50 u-cursor-pointer u-display-flex u-flex-direction-column u-justify-content-space-between u-gap-0p45rem"
            >
              <div>
                {p.has_image && (
                  <img
                    src={`${p.image_url}?v=${p.updated_at || ''}`}
                    alt={p.image_alt || ''}
                    aria-hidden={p.image_alt ? undefined : 'true'}
                    className="u-width-100pct u-height-130px u-object-fit-cover u-border-radius-6px u-margin-bottom-0p55rem"
                  />
                )}
                <div className="u-display-flex u-gap-0p35rem u-flex-wrap-wrap u-margin-bottom-0p3rem">
                  <span className="badge neutral">{p.category_name}</span>
                  <span className="muted u-font-size-0p78rem">{formatDate(p.publish_at)}</span>
                </div>
                <h3 className="u-margin-0-0-0p25rem u-font-weight-600 u-font-size-0p98rem u-color-slate-900">
                  <button
                    type="button"
                    className="link-btn stretched-card-trigger u-color-inherit u-font-weight-inherit u-font-size-inherit u-text-decoration-none"
                    onClick={() => onOpenPost(p.slug)}
                  >
                    {p.title}
                  </button>
                </h3>
                {p.lead_in && (
                  <div className="muted u-font-size-0p84rem u-line-height-1p4">{p.lead_in}</div>
                )}
              </div>
              <div className="u-font-size-0p84rem u-font-weight-600 u-color-primary" aria-hidden="true">Read Article →</div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}


