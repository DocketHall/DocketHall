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

import React, { useCallback, useEffect, useState } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import FormError from '../../../core/FormError.jsx';
import LiveStatus from '../../../core/LiveStatus.jsx';
import LoadError from '../../../core/LoadError.jsx';
import TabList from '../../../core/TabList.jsx';
import Tag from '../../../core/Tag.jsx';
import { api, formatDate, todayIso } from '../../../core/api.js';
import { tabPanelAttrs } from '../../../core/a11y.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import { useToast } from '../../../core/toast.jsx';
import { useUrlTab } from '../../../core/useUrlTab.js';
import { counted } from '../../../core/words.js';
import type { DigestIssue, DigestItem, DigestSection } from '../../../admin/integrations/types.js';

interface AudienceOption {
  id: string;
  label: string;
  kind: 'list' | 'group';
  count: number;
}

interface AudienceData {
  lists: AudienceOption[];
  groups: AudienceOption[];
}

const SECTION_KIND_LABELS: Record<DigestSection['kind'], string> = {
  announcements: 'Announcements',
  events: 'Events',
  meetings: 'Meetings',
  note: 'Did You Know?',
};

const TABS = ['send', 'digests'];

function AudiencePicker({
  audiences,
  selected,
  onToggle,
}: {
  audiences: AudienceData;
  selected: string[];
  onToggle: (id: string) => void;
}) {
  return (
    <div className="row">
      <fieldset className="field field-main surface box-pad">
        <legend><strong>Mailing Lists</strong></legend>
        <div className="list-grid gap-above">
          {audiences.lists.map((item) => (
            <label key={item.id} className="check-row">
              <input
                type="checkbox"
                checked={selected.includes(item.id)}
                onChange={() => onToggle(item.id)}
              />
              <span>{item.label} <span className="muted">({item.count})</span></span>
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset className="field field-main surface box-pad">
        <legend><strong>DocketHall Groups</strong></legend>
        <div className="list-grid gap-above">
          {audiences.groups.map((item) => (
            <label key={item.id} className="check-row">
              <input
                type="checkbox"
                checked={selected.includes(item.id)}
                onChange={() => onToggle(item.id)}
              />
              <span>{item.label} <span className="muted">({item.count})</span></span>
            </label>
          ))}
        </div>
      </fieldset>
    </div>
  );
}

export default function NewslettersManagePage({ initialTab = '' }: { initialTab?: string }) {
  usePageTitle('Newsletters & Groups');
  const showToast = useToast();
  const [tab, setTab] = useUrlTab('newsletters-manage', TABS, 'send', initialTab);
  const [audiences, setAudiences] = useState<AudienceData>({ lists: [], groups: [] });
  const [loadError, setLoadError] = useState('');

  // Quick send state
  const [selectedAudiences, setSelectedAudiences] = useState<string[]>(['all']);
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [linkPath, setLinkPath] = useState('');
  const [sending, setSending] = useState(false);
  const [sendMsg, setSendMsg] = useState('');
  const [sendError, setSendError] = useState<unknown>(null);

  // Weekly digest state
  const [digests, setDigests] = useState<DigestIssue[]>([]);
  const [editing, setEditing] = useState<DigestIssue | null>(null);
  const [digestAudiences, setDigestAudiences] = useState<string[]>(['all']);
  const [digestMsg, setDigestMsg] = useState('');
  const [digestError, setDigestError] = useState<unknown>(null);
  const [busy, setBusy] = useState<'build' | 'save' | 'test' | 'send' | null>(null);
  const today = todayIso();
  const [windowStart, setWindowStart] = useState(today);
  const [windowEnd, setWindowEnd] = useState(today);
  const [newSubject, setNewSubject] = useState('');
  const [newSubtitle, setNewSubtitle] = useState('');
  const [newNote, setNewNote] = useState('');

  const loadAudiences = useCallback(async () => {
    try {
      const data = await api<AudienceData>('/api/communications/newsletters/audiences');
      setAudiences({ lists: data.lists || [], groups: data.groups || [] });
      setLoadError('');
    } catch (err) {
      setLoadError((err as Error).message || 'Could not load audiences.');
    }
  }, []);

  const loadDigests = useCallback(async () => {
    try {
      const res = await api<{ digests: DigestIssue[] }>('/api/communications/newsletters/digests');
      setDigests(res.digests || []);
    } catch (err) {
      setDigestError(err);
    }
  }, []);

  useEffect(() => {
    loadAudiences();
    loadDigests();
  }, [loadAudiences, loadDigests]);

  function toggleIn(list: string[], id: string): string[] {
    return list.includes(id) ? list.filter((x) => x !== id) : [...list, id];
  }

  async function handleSendEmail(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedAudiences.length) {
      setSendError(new Error('Select at least one mailing list or DocketHall group.'));
      return;
    }
    setSending(true);
    setSendError(null);
    setSendMsg('');
    try {
      const res = await api<{ queued: boolean; recipient_count: number }>('/api/communications/newsletters/send', {
        method: 'POST',
        body: JSON.stringify({
          audiences: selectedAudiences,
          subject: subject.trim(),
          body: body.trim(),
          link_path: linkPath.trim(),
        }),
      });
      const ok = `Email queued for ${counted(res.recipient_count, 'recipient')}.`;
      setSendMsg(ok);
      showToast(ok, 'ok');
      setSubject('');
      setBody('');
      setLinkPath('');
    } catch (err) {
      setSendError(err);
    } finally {
      setSending(false);
    }
  }

  function replaceDigest(updated: DigestIssue) {
    setDigests((prev) => {
      const exists = prev.some((d) => d.id === updated.id);
      return exists ? prev.map((d) => (d.id === updated.id ? updated : d)) : [updated, ...prev];
    });
    setEditing(updated);
    setDigestAudiences((updated.topic || 'all').split(',').map((x) => x.trim()).filter(Boolean));
  }

  async function handleBuildDigest(e: React.FormEvent) {
    e.preventDefault();
    if (!digestAudiences.length) {
      setDigestError(new Error('Select at least one mailing list or DocketHall group.'));
      return;
    }
    setBusy('build');
    setDigestError(null);
    setDigestMsg('');
    try {
      const created = await api<DigestIssue>('/api/communications/newsletters/digests/build', {
        method: 'POST',
        body: JSON.stringify({
          window_start: windowStart,
          window_end: windowEnd,
          topic: digestAudiences.join(','),
          subject: newSubject.trim(),
          subtitle: newSubtitle.trim(),
          note: newNote.trim(),
        }),
      });
      replaceDigest(created);
      setNewSubject('');
      setNewSubtitle('');
      setNewNote('');
      const ok = `Created digest draft "${created.subject}".`;
      setDigestMsg(ok);
      showToast(ok, 'ok');
    } catch (err) {
      setDigestError(err);
    } finally {
      setBusy(null);
    }
  }

  function updateItem(sIdx: number, iIdx: number, patch: Partial<DigestItem>) {
    if (!editing) return;
    setEditing({
      ...editing,
      sections: editing.sections.map((sec, si) => (
        si !== sIdx ? sec : {
          ...sec,
          items: sec.items.map((it, ii) => (ii === iIdx ? { ...it, ...patch } : it)),
        }
      )),
    });
  }

  function addItem(sIdx: number) {
    if (!editing) return;
    setEditing({
      ...editing,
      sections: editing.sections.map((sec, si) => (
        si !== sIdx ? sec : {
          ...sec,
          items: [...sec.items, sec.kind === 'note' ? { body: '' } : { title: '', body: '' }],
        }
      )),
    });
  }

  function removeItem(sIdx: number, iIdx: number) {
    if (!editing) return;
    setEditing({
      ...editing,
      sections: editing.sections.map((sec, si) => (
        si !== sIdx ? sec : { ...sec, items: sec.items.filter((_, ii) => ii !== iIdx) }
      )),
    });
  }

  async function handleSaveDigest() {
    if (!editing) return;
    setBusy('save');
    setDigestError(null);
    setDigestMsg('');
    try {
      const updated = await api<DigestIssue>(`/api/communications/newsletters/digests/${editing.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          subject: editing.subject,
          subtitle: editing.subtitle,
          topic: digestAudiences.join(',') || 'all',
          sections: editing.sections,
        }),
      });
      replaceDigest(updated);
      setDigestMsg('Draft saved.');
      showToast('Digest draft saved', 'ok');
    } catch (err) {
      setDigestError(err);
    } finally {
      setBusy(null);
    }
  }

  async function handleTestDigest() {
    if (!editing) return;
    setBusy('test');
    setDigestError(null);
    setDigestMsg('');
    try {
      const res = await api<{ ok: boolean; sent_to: string }>(
        `/api/communications/newsletters/digests/${editing.id}/test`,
        { method: 'POST' },
      );
      const ok = `Test digest sent to ${res.sent_to}.`;
      setDigestMsg(ok);
      showToast(ok, 'ok');
    } catch (err) {
      setDigestError(err);
    } finally {
      setBusy(null);
    }
  }

  async function handleSendDigest() {
    if (!editing) return;
    setBusy('send');
    setDigestError(null);
    setDigestMsg('');
    try {
      const res = await api<{ ok: boolean; slug: string; recipient_count: number }>(
        `/api/communications/newsletters/digests/${editing.id}/send`,
        { method: 'POST' },
      );
      const ok = `Digest queued for ${counted(res.recipient_count, 'recipient')}.`;
      setDigestMsg(ok);
      showToast(ok, 'ok');
      setEditing(null);
      await loadDigests();
    } catch (err) {
      setDigestError(err);
    } finally {
      setBusy(null);
    }
  }

  return (
    <section id="section-newsletters-manage">
      <div className="between gap-below">
        <div>
          <h1 className="flush">Newsletters &amp; Groups</h1>
          <p className="muted subtitle">
            Send emails and branded weekly digests to mailing list members and DocketHall groups (users, roles, boards, and departments). Recipients are deduplicated automatically.
          </p>
        </div>
      </div>

      {loadError && (
        <LoadError what="Mailing lists and groups" message={loadError} onRetry={loadAudiences} />
      )}

      <TabList
        label="Newsletters sections"
        prefix="newsletters-manage"
        tab={tab}
        onTab={setTab}
        tabs={[
          ['send', 'Send Email'],
          ['digests', `Weekly Digests (${digests.length})`],
        ]}
      />

      <div {...tabPanelAttrs('newsletters-manage', tab)}>
        {tab === 'send' && (
          <div className="card">
            <h2 className="flush">Email Lists &amp; DocketHall Groups</h2>
            <p className="muted subtitle gap-below">
              Pick one or more mailing lists and/or DocketHall groups. If someone appears in multiple selections, they receive only one email.
            </p>
            <form onSubmit={handleSendEmail} className="list-grid">
              <FormError error={sendError} fields={{ subject: 'nl-subj', body: 'nl-body', link_path: 'nl-link' }} />
              <AudiencePicker
                audiences={audiences}
                selected={selectedAudiences}
                onToggle={(id) => setSelectedAudiences((prev) => toggleIn(prev, id))}
              />
              <Field label="Subject" required>
                <input id="nl-subj" placeholder="e.g. Important City Hall Update" value={subject} onChange={(e) => setSubject(e.target.value)} />
              </Field>
              <Field label="Message" required>
                <textarea id="nl-body" rows={5} placeholder="Write your message..." value={body} onChange={(e) => setBody(e.target.value)} />
              </Field>
              <Field label="Optional Link URL or Path (e.g. /#notices or https://...)">
                <input id="nl-link" placeholder="/#notices" value={linkPath} onChange={(e) => setLinkPath(e.target.value)} />
              </Field>
              <div>
                <BusyButton type="submit" className="btn sm primary" busy={sending}>
                  {sending ? 'Sending…' : 'Send Email'}
                </BusyButton>
              </div>
              <LiveStatus className="ok-msg">{sendMsg}</LiveStatus>
            </form>
          </div>
        )}

        {tab === 'digests' && (
          <div className="card list-grid">
            <div>
              <h2 className="flush">Weekly Digest Builder &amp; Archive</h2>
              <p className="muted subtitle">
                Compose branded HTML newsletters with Announcements, Events, Meetings, and Notes, send a test preview to yourself, and publish to the public archive.
              </p>
            </div>
            <FormError error={digestError} />
            <LiveStatus className="ok-msg">{digestMsg}</LiveStatus>

            <form onSubmit={handleBuildDigest} className="surface box-pad list-grid">
              <strong className="flush">Create New Digest Draft</strong>
              <AudiencePicker
                audiences={audiences}
                selected={digestAudiences}
                onToggle={(id) => setDigestAudiences((prev) => toggleIn(prev, id))}
              />
              <div className="row">
                <Field label="Start Date" required>
                  <input type="date" value={windowStart} onChange={(e) => setWindowStart(e.target.value)} />
                </Field>
                <Field label="End Date" required>
                  <input type="date" value={windowEnd} onChange={(e) => setWindowEnd(e.target.value)} />
                </Field>
              </div>
              <div className="row">
                <Field label="Subject (optional)" className="field-main">
                  <input
                    placeholder="Auto-filled from date range if left blank"
                    value={newSubject}
                    onChange={(e) => setNewSubject(e.target.value)}
                  />
                </Field>
                <Field label="Subtitle (optional)" className="field-main">
                  <input
                    placeholder="Weekly Announcements & Meetings"
                    value={newSubtitle}
                    onChange={(e) => setNewSubtitle(e.target.value)}
                  />
                </Field>
              </div>
              <Field label="Did You Know? Note (optional)">
                <textarea rows={2} value={newNote} onChange={(e) => setNewNote(e.target.value)} />
              </Field>
              <div>
                <BusyButton type="submit" className="btn sm primary" busy={busy === 'build'}>
                  {busy === 'build' ? 'Creating…' : 'Create Digest Draft'}
                </BusyButton>
              </div>
            </form>

            {editing && editing.status !== 'sent' && (
              <div className="surface box-pad list-grid">
                <div className="between">
                  <strong className="flush">Editing Draft: {editing.slug}</strong>
                  <button type="button" className="btn sm" onClick={() => setEditing(null)}>Close Editor</button>
                </div>
                <AudiencePicker
                  audiences={audiences}
                  selected={digestAudiences}
                  onToggle={(id) => setDigestAudiences((prev) => toggleIn(prev, id))}
                />
                <Field label="Subject">
                  <input
                    value={editing.subject}
                    onChange={(e) => setEditing({ ...editing, subject: e.target.value })}
                  />
                </Field>
                <Field label="Subtitle">
                  <input
                    value={editing.subtitle}
                    onChange={(e) => setEditing({ ...editing, subtitle: e.target.value })}
                  />
                </Field>

                {editing.sections.map((sec, sIdx) => (
                  <div key={`${sec.kind}-${sIdx}`} className="list-grid gap-above">
                    <div className="between">
                      <strong>{sec.heading || SECTION_KIND_LABELS[sec.kind] || sec.kind}</strong>
                      <button type="button" className="btn sm" onClick={() => addItem(sIdx)}>
                        + Add {SECTION_KIND_LABELS[sec.kind] || 'Item'}
                      </button>
                    </div>
                    {sec.items.map((item, iIdx) => (
                      <div key={iIdx} className="surface box-pad list-grid">
                        {sec.kind !== 'note' && (
                          <div className="row">
                            <Field label="Title" className="field-main">
                              <input
                                value={item.title || ''}
                                onChange={(e) => updateItem(sIdx, iIdx, { title: e.target.value })}
                              />
                            </Field>
                            {(sec.kind === 'events' || sec.kind === 'meetings') && (
                              <Field label="When">
                                <input
                                  value={item.when || ''}
                                  onChange={(e) => updateItem(sIdx, iIdx, { when: e.target.value })}
                                />
                              </Field>
                            )}
                            {sec.kind === 'events' && (
                              <Field label="Location">
                                <input
                                  value={item.location || ''}
                                  onChange={(e) => updateItem(sIdx, iIdx, { location: e.target.value })}
                                />
                              </Field>
                            )}
                            {sec.kind === 'meetings' && (
                              <div className="field">
                                <label htmlFor={`nl-dg-status-${sIdx}-${iIdx}`}>Status</label>
                                <select
                                  id={`nl-dg-status-${sIdx}-${iIdx}`}
                                  value={item.status || ''}
                                  onChange={(e) => updateItem(sIdx, iIdx, { status: e.target.value })}
                                >
                                  <option value="">Regular</option>
                                  <option value="special">Special Meeting</option>
                                  <option value="rescheduled">Rescheduled</option>
                                  <option value="cancelled">Cancelled</option>
                                </select>
                              </div>
                            )}
                          </div>
                        )}
                        <Field label="Body">
                          <textarea
                            rows={2}
                            value={item.body || ''}
                            onChange={(e) => updateItem(sIdx, iIdx, { body: e.target.value })}
                          />
                        </Field>
                        {sec.kind === 'announcements' && (
                          <Field label="Optional Link URL">
                            <input
                              placeholder="https://..."
                              value={item.url || ''}
                              onChange={(e) => updateItem(sIdx, iIdx, { url: e.target.value })}
                            />
                          </Field>
                        )}
                        <div>
                          <button type="button" className="btn sm danger" onClick={() => removeItem(sIdx, iIdx)}>
                            Remove Item
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                ))}

                <div className="cluster gap-above">
                  <BusyButton type="button" className="btn sm" busy={busy === 'save'} onClick={handleSaveDigest}>
                    {busy === 'save' ? 'Saving…' : 'Save Draft'}
                  </BusyButton>
                  <BusyButton type="button" className="btn sm" busy={busy === 'test'} onClick={handleTestDigest}>
                    {busy === 'test' ? 'Sending Test…' : 'Send Test Email'}
                  </BusyButton>
                  <BusyButton type="button" className="btn sm primary" busy={busy === 'send'} onClick={handleSendDigest}>
                    {busy === 'send' ? 'Sending…' : 'Send Digest'}
                  </BusyButton>
                </div>
              </div>
            )}

            {digests.length > 0 && (
              <div className="list-grid">
                <strong className="flush">Recent Digests</strong>
                {digests.map((d) => (
                  <div key={d.id} className="surface box-pad between">
                    <div>
                      <div className="cluster">
                        <strong>{d.subject}</strong>
                        <Tag tone={d.status === 'sent' ? 'ok' : 'warn'}>
                          {d.status === 'sent' ? `Sent (${d.recipient_count})` : 'Draft'}
                        </Tag>
                      </div>
                      <div className="muted subtitle">
                        {d.window_start} – {d.window_end} · Audience: {d.topic}
                        {d.sent_at ? ` · Sent ${formatDate(d.sent_at)}` : ''}
                      </div>
                    </div>
                    <div className="cluster">
                      {d.status === 'sent' ? (
                        <a
                          className="btn sm"
                          href={`/api/subscriptions/bulletins/${encodeURIComponent(d.slug)}`}
                          target="_blank"
                          rel="noreferrer"
                        >
                          View Archive
                        </a>
                      ) : (
                        <button
                          type="button"
                          className="btn sm"
                          onClick={() => {
                            setEditing(d);
                            setDigestAudiences((d.topic || 'all').split(',').map((x) => x.trim()).filter(Boolean));
                          }}
                        >
                          Edit Draft
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
