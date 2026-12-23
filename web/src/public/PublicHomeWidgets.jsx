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
import { publicOptionalData, publicRequest } from '../core/publicRequest.js';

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
    <div className={heroMode ? '' : 'card'} style={{ marginBottom: 0 }}>
      <form onSubmit={runSearch} className={heroMode ? 'hero-search' : 'row'} style={heroMode ? undefined : { alignItems: 'center', gap: '.5rem' }}>
        <div style={{ position: 'relative', flex: '1 1 180px', minWidth: 'min(200px, 100%)', maxWidth: '100%', display: 'flex', alignItems: 'center' }}>
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            width="16"
            height="16"
            fill="none"
            stroke="var(--cd-slate-500)"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{ position: 'absolute', left: '.7rem', pointerEvents: 'none' }}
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
            style={{ width: '100%', paddingLeft: '2.15rem' }}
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
          <p style={{ margin: '.45rem 0 0', fontSize: '.84rem', color: heroMode ? 'var(--cd-white)' : 'var(--cd-slate-600)' }}>
            {hint}
          </p>
        )}
      </div>

      {Array.isArray(results) && (
        <div
          className={heroMode ? 'card' : ''}
          style={{
            marginTop: '.75rem',
            borderTop: heroMode ? undefined : '1px solid var(--cd-slate-200)',
            paddingTop: '.65rem',
            textAlign: 'left',
            color: 'var(--cd-slate-900)',
          }}
        >
          {results.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>No matching public items found for &ldquo;{q}&rdquo;.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '.4rem', maxHeight: 340, overflowY: 'auto' }}>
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
                    border: '1px solid var(--cd-border-interactive)',
                    background: 'var(--cd-slate-50)',
                    cursor: 'pointer',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '.6rem', minWidth: 0 }}>
                    <ServiceIcon id={item.module_id} size={16} badge />
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: '.92rem', color: 'var(--cd-slate-900)' }}>{item.title}</div>
                      {item.subtitle && <div className="muted" style={{ fontSize: '.8rem', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.subtitle}</div>}
                    </div>
                  </div>
                  <span className="badge neutral" style={{ flexShrink: 0 }}>{item.module_label}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}


/** Says that a part of the home page is missing, rather than leaving it out without a word. */
function MissingPart({ children }) {
  return <p role="status" className="muted">{children} Reload the page to try again.</p>;
}

export function TransparencySnapshotBar({ onSelectTab }) {
  const [metrics, setMetrics] = useState([]);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    publicOptionalData('/api/public/transparency', { metrics: [] })
      .then((d) => setMetrics(Array.isArray(d.metrics) ? d.metrics : []))
      .catch(() => setFailed(true));
  }, []);
  if (failed) return <MissingPart>City statistics could not be loaded.</MissingPart>;
  if (!metrics.length) return null;
  return (
    <div className="card" style={{ marginBottom: 0 }}>
      <div className="between card-band" style={{ flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: '.95rem', display: 'inline' }}>City Transparency Snapshot</h2>
          <span className="muted" style={{ fontSize: '.8rem', marginLeft: '.5rem' }}>Live public counts (YTD &amp; upcoming)</span>
        </div>
        <button type="button" className="btn sm" onClick={() => onSelectTab('transparency')}>
          Full Performance Dashboard <span aria-hidden="true">→</span>
        </button>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 150px), 1fr))', gap: '.6rem' }}>
        {metrics.map((m) => (
          <button
            key={m.label}
            type="button"
            onClick={() => onSelectTab(m.tab)}
            style={{
              textAlign: 'left',
              padding: '.6rem .75rem',
              borderRadius: 8,
              border: '1px solid var(--cd-border-interactive)',
              background: 'var(--cd-slate-50)',
              cursor: 'pointer',
            }}
          >
            <div style={{ fontSize: '1.35rem', fontWeight: 700, color: 'var(--cd-primary)' }}>{m.value}</div>
            <div className="muted" style={{ fontSize: '.78rem' }}>{m.label}</div>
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

  const [failed, setFailed] = useState(false);

  useEffect(() => {
    publicOptionalData('/api/subscriptions/topics', { topics: [] })
      .then((d) => {
        const list = Array.isArray(d.topics) ? d.topics : [];
        setTopics(list);
        setSelected(list.map((t) => t.id));
      })
      .catch(() => setFailed(true));
  }, []);

  if (failed) return <MissingPart>Email alert sign-up could not be loaded.</MissingPart>;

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
      <div className="card-band" style={{ display: 'flex', alignItems: 'center', gap: '.65rem' }}>
        <ServiceIcon id="alerts" size={20} badge />
        <h2 style={{ fontSize: '1.1rem' }}>{t('Public Email Alerts')}</h2>
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ flex: 1, minWidth: 'min(100%, 260px)' }}>
          <p className="muted" style={{ margin: '0 0 .75rem', fontSize: '.9rem' }}>
            {t('Subscribe to receive automatic email alerts whenever new city agendas, code updates, notices, or public records are published.')}
          </p>
          <fieldset style={{ border: 0, padding: 0, margin: '0 0 .75rem' }}>
            <legend className="sr-only">{t('Alert topics')}</legend>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.5rem 1.25rem' }}>
              {topics.map((tp) => (
                <label key={tp.id} style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', minHeight: 24, padding: '2px 0', fontSize: '.9rem', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    style={{ width: 'auto' }}
                    checked={selected.includes(tp.id)}
                    onChange={() => toggleTopic(tp.id)}
                  />
                  <span>{tp.label}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <form onSubmit={handleSubscribe} style={{ display: 'flex', flexWrap: 'wrap', gap: '.5rem', alignItems: 'flex-end', maxWidth: 680 }}>
            <div className="field" style={{ flex: 1, minWidth: 'min(100%, 200px)' }}>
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
            <div className={msg.isError ? 'error-msg' : 'ok-msg'} style={{ marginTop: '.6rem' }} role={msg.isError ? 'alert' : 'status'}>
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
  const [failed, setFailed] = useState(false);
  const safeLimit = Math.max(1, Math.min(20, Number(limit) || 3));

  useEffect(() => {
    if (!enabled) {
      setPosts([]);
      return;
    }
    publicOptionalData(`/api/blog/public?home_only=true&limit=${safeLimit}`, { posts: [] })
      .then((d) => {
        setPosts(Array.isArray(d?.posts) ? d.posts : []);
        setFailed(false);
      })
      .catch(() => {
        setPosts([]);
        setFailed(true);
      });
  }, [enabled, safeLimit]);

  if (enabled && failed) return <MissingPart>Recent blog posts could not be loaded.</MissingPart>;
  if (!enabled || posts.length === 0) return null;
  const sectionTitle = (heading || '').trim() || 'Latest from the Blog';

  return (
    <div className="card" style={{ marginBottom: 0 }}>
      <div className="between card-band">
        <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 10 }}>
          <ServiceIcon id="blog" size={18} badge />
          <span>{sectionTitle}</span>
        </h2>
        <div className="actions">
          <a href="/api/blog/rss.xml" target="_blank" rel="noreferrer" className="btn sm">RSS<span className="sr-only"> (opens in new tab)</span></a>
          <button type="button" className="btn sm" onClick={onViewAll}>View All Blog Posts <span aria-hidden="true">→</span></button>
        </div>
      </div>
      {styleMode === 'full' ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          {posts.map((p) => (
            <article
              key={p.id}
              style={{
                border: '1px solid var(--cd-slate-200)',
                borderRadius: 8,
                padding: '1rem 1.15rem',
                background: 'var(--cd-slate-50)',
              }}
            >
              {p.has_image && (
                <img
                  src={`${p.image_url}?v=${p.updated_at || ''}`}
                  alt={p.image_alt || ''}
                  aria-hidden={p.image_alt ? undefined : 'true'}
                  className="blog-cover-img"
                />
              )}
              <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', alignItems: 'center', marginBottom: '.35rem' }}>
                <span className="badge neutral">{p.category_name}</span>
                {p.is_featured && (
                  <span className="badge neutral">Featured</span>
                )}
                <span className="muted" style={{ fontSize: '.82rem' }}>
                  {formatDate(p.publish_at)}
                  {p.author_name ? ` · By ${p.author_name}` : ''}
                </span>
              </div>
              <h3 style={{ margin: '0 0 .45rem', fontSize: '1.22rem' }}>
                <a
                  href={`/blog/${encodeURIComponent(p.slug)}`}
                  onClick={(e) => {
                    e.preventDefault();
                    onOpenPost(p.slug);
                  }}
                  style={{ color: 'var(--cd-slate-900)', textDecoration: 'none' }}
                >
                  {p.title}
                </a>
              </h3>
              {p.lead_in && (
                <p className="muted" style={{ margin: '0 0 .65rem', fontSize: '.96rem', lineHeight: 1.5 }}>{p.lead_in}</p>
              )}
              <RichTextContent text={p.body} />
              <div
                className="between"
                style={{ marginTop: '.85rem', paddingTop: '.6rem', borderTop: '1px solid var(--cd-slate-200)', gap: '.5rem' }}
              >
                <div style={{ display: 'flex', gap: '.3rem', flexWrap: 'wrap', alignItems: 'center' }}>
                  {Array.isArray(p.tags) && p.tags.map((t) => (
                    <span key={t} className="badge neutral" style={{ fontSize: '.74rem' }}>#{t}</span>
                  ))}
                  {p.effective_comment_policy !== 'disabled' && (
                    <span className="muted" style={{ fontSize: '.82rem' }}>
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
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 240px), 1fr))', gap: '.75rem' }}>
          {posts.map((p) => (
            <article
              key={p.id}
              style={{
                position: 'relative',
                border: '1px solid var(--cd-slate-200)',
                borderRadius: 8,
                padding: '.75rem .9rem',
                background: 'var(--cd-slate-50)',
                cursor: 'pointer',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                gap: '.45rem',
              }}
            >
              <div>
                {p.has_image && (
                  <img
                    src={`${p.image_url}?v=${p.updated_at || ''}`}
                    alt={p.image_alt || ''}
                    aria-hidden={p.image_alt ? undefined : 'true'}
                    style={{ width: '100%', height: 130, objectFit: 'cover', borderRadius: 6, marginBottom: '.55rem' }}
                  />
                )}
                <div style={{ display: 'flex', gap: '.35rem', flexWrap: 'wrap', marginBottom: '.3rem' }}>
                  <span className="badge neutral">{p.category_name}</span>
                  <span className="muted" style={{ fontSize: '.78rem' }}>{formatDate(p.publish_at)}</span>
                </div>
                <h3 style={{ margin: '0 0 .25rem', fontWeight: 600, fontSize: '.98rem', color: 'var(--cd-slate-900)' }}>
                  <button
                    type="button"
                    className="link-btn stretched-card-trigger"
                    onClick={() => onOpenPost(p.slug)}
                    style={{ color: 'inherit', fontWeight: 'inherit', fontSize: 'inherit', textDecoration: 'none' }}
                  >
                    {p.title}
                  </button>
                </h3>
                {p.lead_in && (
                  <div className="muted" style={{ fontSize: '.84rem', lineHeight: 1.4 }}>{p.lead_in}</div>
                )}
              </div>
              <div style={{ fontSize: '.84rem', fontWeight: 600, color: 'var(--cd-primary)' }} aria-hidden="true">Read Article →</div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}


