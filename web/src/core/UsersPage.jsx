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

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { confirmAction } from './ConfirmDialog.jsx';
import { handleTabListKeyDown, tabAttrs, tabPanelAttrs } from './a11y.js';
import ModalDialog from './ModalDialog.jsx';
import { ROLE_LABELS, api, formatDate } from './api.js';
import ActionMenu from './ActionMenu.jsx';
import { InlineEditable } from './InlineEditable.jsx';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';
import BusyButton from './BusyButton.jsx';
import FormError from './FormError.jsx';
import RequiredMark from './RequiredMark.jsx';
import { useViewFocus } from './useViewFocus.js';
import { usePageTitle } from './pageTitle.js';

const USERS_TABS = ['directory', 'add', 'security'];

const MODULE_LABELS = {
  core: 'Core & Settings',
  agendas: 'Agendas & Minutes',
  permits: 'Building & Zoning Permits',
  complaints: '311 & Code Enforcement',
  citations: 'Municipal Citations',
  utilities: 'Utility Billing',
  records: 'Records & FOIA',
  licensing: 'Licensing & Compliance',
  communications: 'Website & Communications',
  calendar: 'City Calendar & Rentals',
  codification: 'City Code & Rules',
};

// The fields a position fills in, and the value of the list when an administrator fills them in by hand.
const CUSTOM = 'custom';
const NO_PERMISSIONS = []; // one array, so effects that depend on the catalog do not rerun

/** What an account of this type, with these extra permissions, can do, in the catalog's words. */
function AccessSummary({ role, extra, typePermissions, catalog }) {
  const held = new Set([...(typePermissions[role] || []), ...extra]);
  if (held.has('agendas.submit')) held.add('agendas.view');
  const can = catalog.filter(p => held.has(p.key));
  if (!typePermissions[role] || can.length === 0) return null;
  return (
    <div className="u-font-size-0p86rem u-margin-0p5rem-0" aria-live="polite">
      <strong>This person will be able to:</strong>
      <ul className="u-margin-0p25rem-0-0 u-padding-left-1p2rem">
        {can.map(p => <li key={p.key}>{p.label}</li>)}
      </ul>
    </div>
  );
}

function moduleTitle(modId) {
  if (MODULE_LABELS[modId]) return MODULE_LABELS[modId];
  return (modId || 'Other').replace(/[_-]+/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
}

export default function UsersPage({ me, permissionsCatalog = NO_PERMISSIONS, initialTab = '' }) {
  const [tab, setTab] = useUrlTab('users', USERS_TABS, 'directory', initialTab);
  usePageTitle({ directory: 'Users Directory', add: 'Add User', security: 'Two-Factor Sign-In' }[tab]);
  const [users, setUsers] = useState([]);
  const [loadError, setLoadError] = useState('');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [email, setEmail] = useState('');
  const [title, setTitle] = useState('');
  const [role, setRole] = useState('council_member');
  const [newPerms, setNewPerms] = useState([]);
  const [positions, setPositions] = useState([]);
  const [typePermissions, setTypePermissions] = useState({});
  const [position, setPosition] = useState('');
  const [customOpen, setCustomOpen] = useState(false);
  const [grantsRole, setGrantsRole] = useState('');
  const [grantsPosition, setGrantsPosition] = useState(CUSTOM);
  const [loaded, setLoaded] = useState(false);
  const [err, setErr] = useState(null);
  const [pwBanner, setPwBanner] = useState(null);
  const [copied, setCopied] = useState(false);
  const [userSearch, setUserSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [grantsUser, setGrantsUser] = useState(null);
  const [grantsDraft, setGrantsDraft] = useState([]);
  const [savingGrants, setSavingGrants] = useState(false);
  const [grantsError, setGrantsError] = useState(null);
  const showToast = useToast();

  const { groupedPerms, permByKey } = useMemo(() => {
    const groups = new Map();
    const byKey = new Map();
    for (const p of permissionsCatalog) {
      byKey.set(p.key, p);
      const modId = p.module || 'other';
      if (!groups.has(modId)) groups.set(modId, []);
      groups.get(modId).push(p);
    }
    return {
      groupedPerms: Array.from(groups.entries()).map(([id, items]) => ({ id, title: moduleTitle(id), items })),
      permByKey: byKey,
    };
  }, [permissionsCatalog]);

  const filteredUsers = useMemo(() => {
    const q = userSearch.trim().toLowerCase();
    return users.filter(u => {
      if (roleFilter === '_staff_council') {
        if (!['admin', 'admin_staff', 'non_admin_staff', 'council_member'].includes(u.role)) return false;
      } else if (roleFilter && u.role !== roleFilter) {
        return false;
      }
      if (!q) return true;
      return `${u.first_name || ''} ${u.last_name || ''} ${u.username || ''} ${u.email || ''} ${u.title || ''}`.toLowerCase().includes(q);
    });
  }, [users, userSearch, roleFilter]);

  const loadUsers = useCallback(async () => {
    try {
      const list = await api('/api/users');
      setUsers(Array.isArray(list) ? list : []);
      setLoadError('');
      setLoaded(true);
    } catch (error) {
      setLoadError(error.message);
      throw error;
    }
  }, []);

  useEffect(() => {
    loadUsers().catch(() => {});
  }, [loadUsers]);

  // Modules can be turned on or off while this page is open, which changes what a position grants.
  useEffect(() => {
    api('/api/users/positions')
      .then((data) => {
        setPositions(Array.isArray(data?.positions) ? data.positions : []);
        setTypePermissions(data?.type_permissions || {});
      })
      .catch(() => setCustomOpen(true)); // the fields can still be filled in by hand
  }, [permissionsCatalog]);

  const choosePosition = (key) => {
    setPosition(key);
    const chosen = positions.find(p => p.key === key);
    if (!chosen) {
      setCustomOpen(true);
      return;
    }
    setRole(chosen.role);
    setNewPerms(chosen.permissions);
  };

  useEffect(() => {
    const onAiAction = () => loadUsers().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadUsers]);

  const toggleNewPerm = (key) => {
    setPosition(CUSTOM);
    setNewPerms(prev => (prev.includes(key) ? prev.filter(p => p !== key) : [...prev, key]));
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    setErr(null);
    try {
      const created = await api('/api/users', {
        method: 'POST',
        body: JSON.stringify({
          email: email.trim(),
          first_name: firstName.trim(),
          last_name: lastName.trim(),
          title: title.trim(),
          role,
          permissions: newPerms,
        }),
      });
      setFirstName('');
      setLastName('');
      setEmail('');
      setTitle('');
      setRole('council_member');
      setNewPerms([]);
      setPosition('');
      setCustomOpen(false);
      setPwBanner({ username: created.username, password: created.generated_password });
      setCopied(false);
      setTab('directory');
      await loadUsers().catch(() => {}); // the directory says so itself
    } catch (error) {
      setErr(error);
    }
  };

  const openGrantsModal = (u) => {
    setGrantsError(null);
    setGrantsUser(u);
    setGrantsRole(u.role);
    setGrantsPosition(CUSTOM);
    setGrantsDraft(Array.isArray(u.permissions) ? [...u.permissions] : []);
  };

  const chooseGrantsPosition = (key) => {
    setGrantsPosition(key);
    const chosen = positions.find(p => p.key === key);
    setGrantsRole(chosen ? chosen.role : grantsUser.role);
    setGrantsDraft(chosen ? chosen.permissions : [...(grantsUser.permissions || [])]);
  };

  const toggleDraftPerm = (key) => {
    setGrantsPosition(CUSTOM);
    setGrantsDraft(prev => (prev.includes(key) ? prev.filter(p => p !== key) : [...prev, key]));
  };

  const handleSaveGrants = async () => {
    if (!grantsUser) return;
    setSavingGrants(true);
    setGrantsError(null);
    try {
      await api(`/api/users/${grantsUser.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          permissions: grantsDraft,
          ...(grantsRole !== grantsUser.role ? { role: grantsRole } : {}),
        }),
      });
      setGrantsUser(null);
      await loadUsers();
      showToast('Access updated.', 'success');
    } catch (error) {
      setGrantsError(error);
    } finally {
      setSavingGrants(false);
    }
  };

  const changeRole = async (u, nextRole) => {
    const grants = (u.permissions || []).length;
    const ok = await confirmAction({
      title: 'Change user type',
      message: `Change ${u.username} from ${ROLE_LABELS[u.role] || u.role} to ${ROLE_LABELS[nextRole] || nextRole}?${grants ? ` Their ${grants} extra module grant(s) will be removed.` : ''}`,
      confirmLabel: 'Change User Type',
      danger: false,
    });
    if (!ok) return;
    try {
      await api(`/api/users/${u.id}`, { method: 'PATCH', body: JSON.stringify({ role: nextRole }) });
      await loadUsers();
    } catch (error) {
      showToast(error.message, 'error');
    }
  };

  return (
    <section id="section-users">
      <h1>Manage Users</h1>

      {pwBanner && (
        <div className="banner show" role="status">
          <div>
            <strong>Temporary password for {pwBanner.username}:</strong>{' '}
            <code>{pwBanner.password}</code>{' '}
            <span className="muted">(shown once)</span>
          </div>
          <div className="actions">
            <button
              type="button"
              className="btn sm"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(pwBanner.password);
                  setCopied(true);
                } catch {
                  // The clipboard is missing or blocked in non-HTTPS or restricted contexts.
                  showToast('The password could not be copied. Select it and copy it yourself.', 'error');
                }
              }}
            >
              {copied ? 'Copied' : 'Copy'}
            </button>
            <button type="button" className="btn sm" onClick={() => setPwBanner(null)}>
              Dismiss
            </button>
          </div>
        </div>
      )}

      <div className="tabs" role="tablist" aria-label="User management sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'directory'} {...tabAttrs('users', 'directory', tab)} tabIndex={tab === 'directory' ? 0 : -1} type="button" className={`btn sm${tab === 'directory' ? ' active' : ''}`} onClick={() => setTab('directory')}>
          Users Directory ({users.length})
        </button>
        <button role="tab" aria-selected={tab === 'add'} {...tabAttrs('users', 'add', tab)} tabIndex={tab === 'add' ? 0 : -1} type="button" className={`btn sm${tab === 'add' ? ' active' : ''}`} onClick={() => setTab('add')}>
          + Add User
        </button>
        {!me?.is_platform_support && (
          <button role="tab" aria-selected={tab === 'security'} {...tabAttrs('users', 'security', tab)} tabIndex={tab === 'security' ? 0 : -1} type="button" className={`btn sm${tab === 'security' ? ' active' : ''}`} onClick={() => setTab('security')}>
            Two-Factor Sign-In
          </button>
        )}
      </div>
      <div {...tabPanelAttrs('users', tab)}>

      {tab === 'add' && (
      <div className="card">
        <h2>Add User</h2>
        <form id="add-user-form" onSubmit={handleCreate} className="row">
          <FormError error={err} fields={{ email: 'new-email', first_name: 'new-first-name', last_name: 'new-last-name', title: 'new-title', role: 'new-role' }} />
          <div className="field">
            <label htmlFor="new-email">Email<RequiredMark /></label>
            <input
              id="new-email"
              type="email"
              required
              autoComplete="email"
              placeholder="e.g. jsmith@city.gov"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="new-first-name">First Name (optional)</label>
            <input
              id="new-first-name"
              maxLength={100}
              placeholder="e.g. Jane"
              value={firstName}
              onChange={(e) => setFirstName(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="new-last-name">Last Name (optional)</label>
            <input
              id="new-last-name"
              maxLength={100}
              placeholder="e.g. Smith"
              value={lastName}
              onChange={(e) => setLastName(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="new-title">Department / Title (optional)</label>
            <input
              id="new-title"
              placeholder="e.g. City Engineer, Planning"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          {positions.length > 0 && (
            <div className="field">
              <label htmlFor="new-position">Position<RequiredMark /></label>
              <select id="new-position" required value={position} onChange={(e) => choosePosition(e.target.value)}>
                <option value="" disabled>Choose their job…</option>
                {positions.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
                <option value={CUSTOM}>Custom</option>
              </select>
            </div>
          )}
        </form>
        {position && position !== CUSTOM && (
          <AccessSummary role={role} extra={newPerms} typePermissions={typePermissions} catalog={permissionsCatalog} />
        )}
        <details open={customOpen} onToggle={(e) => setCustomOpen(e.currentTarget.open)} className="u-margin-top-0p75rem">
          <summary>Customize</summary>
          <div className="field u-margin-top-0p6rem">
            <label htmlFor="new-role">User Type</label>
            <select id="new-role" value={role} onChange={(e) => { setPosition(CUSTOM); setRole(e.target.value); }}>
              <option value="council_member">Council Member</option>
              <option value="admin_staff">Administrative Staff</option>
              <option value="non_admin_staff">Non-Administrative Staff</option>
              <option value="applicant">Applicant / Citizen</option>
              <option value="read_only">Read-Only</option>
            </select>
          </div>
        {groupedPerms.length > 0 && (
          <div className="u-margin-top-0p95rem">
            <div className="u-font-size-0p86rem u-font-weight-600 u-color-334e68 u-margin-bottom-0p45rem">
              Additional Module Permissions (optional{newPerms.length > 0 ? ` — ${newPerms.length} selected` : ''})
            </div>
            <div className="u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-260px-1fr u-gap-0p75rem">
              {groupedPerms.map(grp => (
                <div key={grp.id} className="u-border-1px-solid-slate-200 u-border-radius-6px u-padding-0p6rem-0p75rem u-background-slate-50">
                  <div className="u-font-size-0p78rem u-font-weight-700 u-text-transform-uppercase u-letter-spacing-0p04em u-color-slate-600 u-margin-bottom-0p4rem">
                    {grp.title}
                  </div>
                  <div className="u-display-flex u-flex-direction-column u-gap-0p35rem">
                    {grp.items.map(p => (
                      <label key={p.key} className="u-display-flex u-align-items-flex-start u-gap-0p45rem u-font-size-0p84rem u-cursor-pointer u-line-height-1p35">
                        <input
                          type="checkbox"
                          className="u-width-auto u-margin-0p18rem-0-0 u-flex-shrink-0"
                          checked={newPerms.includes(p.key)}
                          onChange={() => toggleNewPerm(p.key)}
                        />
                        <span>{p.label}</span>
                      </label>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
        </details>
        <button type="submit" form="add-user-form" className="btn primary u-margin-top-0p95rem">Create User</button>
      </div>
      )}

      {tab === 'security' && !me?.is_platform_support && (
        <TwoFactorCard
          enabled={Boolean(users.find((u) => u.id === me?.id)?.totp_enabled)}
          loaded={users.length > 0}
          onChanged={loadUsers}
        />
      )}

      {tab === 'directory' && (
      <div className="card">
        <div className="u-display-flex u-justify-content-space-between u-align-items-center u-flex-wrap-wrap u-gap-0p75rem u-margin-bottom-0p85rem">
          <h2 className="u-margin-0">Users ({filteredUsers.length} of {users.length})</h2>
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', maxWidth: '100%', minWidth: 0, flex: '1 1 260px' }}>
            <input
              placeholder="Search name, email, or username…"
              aria-label="Search users"
              className="u-flex-1-1-180px u-min-width-0 u-max-width-100pct"
              value={userSearch}
              onChange={(e) => setUserSearch(e.target.value)}
            />
            <select
              aria-label="Filter by user type"
              className="u-max-width-100pct"
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
            >
              <option value="">All User Types</option>
              <option value="_staff_council">Staff &amp; Council Only</option>
              <option value="admin">Admin</option>
              <option value="admin_staff">Administrative Staff</option>
              <option value="non_admin_staff">Non-Administrative Staff</option>
              <option value="council_member">Council Member</option>
              <option value="applicant">Applicant / Citizen</option>
              <option value="read_only">Read-Only</option>
            </select>
          </div>
        </div>
        <div role="region" aria-label="Users directory" tabIndex={0} className="u-overflow-x-auto u-max-width-100pct">
        <table className="responsive-cards" aria-label="Users directory">
          <thead>
            <tr>
              <th scope="col">User</th>
              <th scope="col">Email</th>
              <th scope="col">User Type</th>
              <th scope="col">Module Grants</th>
              <th scope="col">Status</th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loadError ? (
              <tr>
                <td colSpan={6} role="alert" className="error-msg">
                  Could not load users: {loadError}{' '}
                  <button type="button" className="btn sm" onClick={() => loadUsers().catch(() => {})}>Try again</button>
                </td>
              </tr>
            ) : filteredUsers.length === 0 ? (
              <tr><td colSpan={6} className="muted">{loaded ? 'No users match your search or filter.' : 'Loading…'}</td></tr>
            ) : filteredUsers.map(u => {
              const isSelf = me && u.id === me.id;
              const explicit = Array.isArray(u.permissions) ? u.permissions : [];
              return (
                <tr key={u.id}>
                  <td data-label="User">
                    {(() => {
                      const fullName = [u.first_name, u.last_name].filter(Boolean).join(' ');
                      const legacyUsername = u.username && u.username !== u.email ? u.username : '';
                      if (fullName) {
                        return (
                          <>
                            <div>{fullName}</div>
                            {legacyUsername && (
                              <div className="muted u-font-size-0p78rem">{legacyUsername}</div>
                            )}
                          </>
                        );
                      }
                      return legacyUsername ? <span>{legacyUsername}</span> : <span className="muted">—</span>;
                    })()}
                    <InlineEditable
                      value={u.title || ''}
                      placeholder="Add department / title…"
                      title={`Click to edit department / title for ${u.username}`}
                      onSave={async (next) => {
                        await api(`/api/users/${u.id}`, {
                          method: 'PATCH',
                          body: JSON.stringify({ title: next }),
                        });
                        await loadUsers();
                      }}
                    />
                  </td>
                  <td data-label="Email">
                    <InlineEditable
                      value={u.email || ''}
                      placeholder="Add email…"
                      title={`Click to edit email for ${u.username}`}
                      onSave={async (next) => {
                        await api(`/api/users/${u.id}`, {
                          method: 'PATCH',
                          body: JSON.stringify({ email: next }),
                        });
                        await loadUsers();
                      }}
                    />
                    {u.email && (
                      <span
                        className="badge"
                        style={{
                          marginLeft: '.35rem',
                          fontSize: '.72rem',
                          ...(u.email_verified
                            ? { background: 'var(--c-green-100)', color: 'var(--c-green-800)' }
                            : { background: 'var(--c-amber-100)', color: 'var(--c-amber-800)' }),
                        }}
                      >
                        {u.email_verified ? 'Verified' : 'Unverified'}
                      </span>
                    )}
                  </td>
                  <td data-label="User Type">
                    {u.role === 'admin' ? (
                      ROLE_LABELS.admin
                    ) : (
                      <select
                        value={u.role}
                        aria-label={`User type for ${u.username}`}
                        className="u-padding-0p25rem-0p45rem u-font-size-0p85rem"
                        onChange={(e) => changeRole(u, e.target.value)}
                      >
                        <option value="council_member">Council Member</option>
                        <option value="admin_staff">Administrative Staff</option>
                        <option value="non_admin_staff">Non-Administrative Staff</option>
                        <option value="applicant">Applicant / Citizen</option>
                        <option value="read_only">Read-Only</option>
                      </select>
                    )}
                  </td>
                  <td data-label="Module Grants">
                    {u.role === 'admin' ? (
                      <span className="muted u-white-space-nowrap">All permissions (*)</span>
                    ) : (
                      <div className="u-display-flex u-align-items-center u-gap-0p45rem u-flex-wrap-wrap">
                        {explicit.length === 0 ? (
                          <span className="muted u-font-size-0p82rem u-white-space-nowrap">Role preset only</span>
                        ) : (
                          <>
                            {explicit.slice(0, 2).map(key => {
                              const p = permByKey.get(key);
                              return (
                                <span
                                  key={key}
                                  className="badge u-background-blue-50 u-color-blue-700 u-font-weight-500 u-max-width-210px u-overflow-hidden u-text-overflow-ellipsis u-white-space-nowrap"
                                  title={p ? `${p.label} (${key})` : key}
                                >
                                  {p ? p.label : key}
                                </span>
                              );
                            })}
                            {explicit.length > 2 && (
                              <span
                                className="badge u-background-slate-100 u-color-slate-600 u-white-space-nowrap"
                                title={explicit.slice(2).map(k => permByKey.get(k)?.label || k).join('\n')}
                              >
                                +{explicit.length - 2} more
                              </span>
                            )}
                          </>
                        )}
                        <button
                          type="button"
                          className="btn sm u-white-space-nowrap"
                          aria-label={`Edit Grants for ${u.username}`}
                          onClick={() => openGrantsModal(u)}
                        >
                          Edit Grants
                        </button>
                      </div>
                    )}
                  </td>
                  <td data-label="Status">
                    <span className={`badge ${u.is_active ? 'active' : 'disabled'}`}>
                      {u.is_active ? 'Active' : 'Disabled'}
                    </span>
                    {u.totp_enabled && <span className="badge u-margin-left-0p35rem" title="Two-factor sign-in is on">2FA</span>}
                    <div className="muted u-font-size-0p8rem u-margin-top-0p2rem">{u.last_login_at ? `Last login ${formatDate(u.last_login_at)}` : 'Never signed in'}</div>
                  </td>
                  <td data-label="Actions">
                    <ActionMenu
                      label={`Actions for ${u.username}`}
                      items={[
                        {
                          label: 'Send Verification Email',
                          hidden: !u.is_active || !u.email || u.email_verified,
                          onClick: async () => {
                            try {
                              const res = await api(`/api/users/${u.id}/send-verification-email`, { method: 'POST' });
                              showToast(res?.message || `Verification link sent to ${u.email}`, 'success');
                              if (res?.already_verified) await loadUsers();
                            } catch (error) {
                              showToast(error.message || 'Failed to send verification email', 'error');
                            }
                          },
                        },
                        {
                          label: 'Reset Password',
                          hidden: isSelf || u.role === 'admin',
                          onClick: async () => {
                            if (!(await confirmAction({
                              title: 'Reset password',
                              message: `Reset the password for "${u.username}"? Their current password stops working and they are signed out.`,
                              confirmLabel: 'Reset Password',
                              danger: true,
                            }))) return;
                            try {
                              const res = await api(`/api/users/${u.id}/reset-password`, { method: 'POST' });
                              setPwBanner({ username: res.username, password: res.generated_password });
                              setCopied(false);
                            } catch (error) {
                              showToast(`Password was not reset: ${error.message}`, 'error');
                            }
                          },
                        },
                        {
                          label: u.is_active ? 'Disable' : 'Enable',
                          hidden: isSelf,
                          onClick: async () => {
                            if (u.is_active && !(await confirmAction({
                              title: 'Disable user',
                              message: `Disable "${u.username}"? They are signed out immediately and cannot sign in until enabled again.`,
                              confirmLabel: 'Disable User',
                              danger: true,
                            }))) return;
                            try {
                              await api(`/api/users/${u.id}`, {
                                method: 'PATCH',
                                body: JSON.stringify({ is_active: !u.is_active }),
                              });
                              await loadUsers();
                            } catch (error) {
                              showToast(`"${u.username}" was not changed: ${error.message}`, 'error');
                            }
                          },
                        },
                        {
                          label: 'Delete',
                          hidden: isSelf || u.role === 'admin',
                          danger: true,
                          onClick: async () => {
                            if (!(await confirmAction({
                              title: 'Delete user',
                              message: `Delete the account for "${u.username}"? This cannot be undone.`,
                              confirmLabel: 'Delete User',
                              danger: true,
                            }))) return;
                            try {
                              await api(`/api/users/${u.id}`, { method: 'DELETE' });
                              await loadUsers();
                            } catch (error) {
                              showToast(`"${u.username}" was not deleted: ${error.message}`, 'error');
                            }
                          },
                        },
                      ]}
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        </div>
      </div>
      )}

      </div>
      {grantsUser && (
        <ModalDialog
          ariaLabelledBy="grants-modal-title"
          onClose={() => { if (!savingGrants) setGrantsUser(null); }}
          className="modal-backdrop"
        >
          <div className="modal-card lg">
            <div className="between u-margin-bottom-0p4rem">
              <h2 id="grants-modal-title" className="u-margin-0">
                Module Grants — {grantsUser.username}
              </h2>
              <span className="badge u-background-slate-100 u-color-334e68">
                {ROLE_LABELS[grantsUser.role] || grantsUser.role}
              </span>
            </div>
            <p className="muted u-font-size-0p86rem u-margin-top-0 u-margin-bottom-0p85rem">
              Select any additional module permissions to grant beyond this user&apos;s default role preset.
            </p>
            <FormError error={grantsError} />
            {positions.length > 0 && (
              <div className="field u-margin-bottom-0p75rem">
                <label htmlFor="grants-position">Position</label>
                <select id="grants-position" value={grantsPosition} onChange={(e) => chooseGrantsPosition(e.target.value)}>
                  <option value={CUSTOM}>Custom</option>
                  {positions.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
                </select>
              </div>
            )}
            {grantsRole !== grantsUser.role && (
              <p role="status" className="u-font-size-0p86rem">
                Saving changes the user type from {ROLE_LABELS[grantsUser.role] || grantsUser.role} to {ROLE_LABELS[grantsRole] || grantsRole}.
              </p>
            )}
            <AccessSummary role={grantsRole} extra={grantsDraft} typePermissions={typePermissions} catalog={permissionsCatalog} />
            <div className="u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-290px-1fr u-gap-0p75rem">
              {groupedPerms.map(grp => (
                <div key={grp.id} className="u-border-1px-solid-slate-200 u-border-radius-6px u-padding-0p65rem-0p8rem u-background-slate-50">
                  <div className="u-font-size-0p78rem u-font-weight-700 u-text-transform-uppercase u-letter-spacing-0p04em u-color-slate-600 u-margin-bottom-0p45rem">
                    {grp.title}
                  </div>
                  <div className="u-display-flex u-flex-direction-column u-gap-0p4rem">
                    {grp.items.map(p => (
                      <label key={p.key} className="u-display-flex u-align-items-flex-start u-gap-0p45rem u-font-size-0p86rem u-cursor-pointer u-line-height-1p35">
                        <input
                          type="checkbox"
                          className="u-width-auto u-margin-0p18rem-0-0 u-flex-shrink-0"
                          checked={grantsDraft.includes(p.key)}
                          onChange={() => toggleDraftPerm(p.key)}
                        />
                        <span>{p.label}</span>
                      </label>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <div className="between u-margin-top-1rem u-padding-top-0p75rem u-border-top-1px-solid-slate-200">
              <BusyButton
                type="button"
                className="btn sm"
                busy={savingGrants || grantsDraft.length === 0}
                onClick={() => { setGrantsPosition(CUSTOM); setGrantsDraft([]); }}
              >
                Clear Extra Grants ({grantsDraft.length})
              </BusyButton>
              <div className="actions">
                <BusyButton type="button" className="btn" busy={savingGrants} onClick={() => setGrantsUser(null)}>
                  Cancel
                </BusyButton>
                <BusyButton type="button" className="btn primary" busy={savingGrants} onClick={handleSaveGrants}>
                  {savingGrants ? 'Saving…' : 'Save Grants'}
                </BusyButton>
              </div>
            </div>
          </div>
        </ModalDialog>
      )}
    </section>
  );
}

/** Turn two-factor sign-in on or off for the signed-in administrator. */
function TwoFactorCard({ enabled, loaded, onChanged }) {
  const [setup, setSetup] = useState(null);
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const showToast = useToast();
  const setupRef = useViewFocus(setup ? 'setup' : '');

  // A wrong password answers 401 here, which must not be mistaken for an expired session.
  const post = (path, body) => api(path, {
    method: 'POST',
    skipAuthRedirect: true,
    ...(body ? { body: JSON.stringify(body) } : {}),
  });

  const run = async (fn) => {
    setBusy(true);
    setError('');
    try {
      await fn();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const submit = (e) => {
    e.preventDefault();
    run(async () => {
      await post(`/api/auth/totp/${enabled ? 'disable' : 'enable'}`, { password, code: code.trim() });
      setSetup(null);
      setPassword('');
      setCode('');
      showToast(enabled ? 'Two-factor sign-in is off.' : 'Two-factor sign-in is on. Other sessions were signed out.', 'success');
      await onChanged().catch(() => {});
    });
  };

  return (
    <div className="card u-max-width-620px">
      <h2>Two-Factor Sign-In for Your Account</h2>
      <p className="muted">
        Adds a 6-digit code from an authenticator app to your password. Status:{' '}
        <span className={`badge ${enabled ? 'active' : 'draft'}`}>{!loaded ? 'Loading…' : enabled ? 'On' : 'Off'}</span>
      </p>
      {!enabled && !setup && (
        <BusyButton
          type="button"
          className="btn primary"
          busy={busy || !loaded}
          onClick={() => run(async () => setSetup(await post('/api/auth/totp/setup')))}
        >
          Set Up Two-Factor Sign-In
        </BusyButton>
      )}
      {!enabled && setup && (
        <div ref={setupRef}>
          <p>1. Scan this code with an authenticator app, or type the key into it.</p>
          {setup.qr_svg && (
            <img
              src={`data:image/svg+xml;utf8,${encodeURIComponent(setup.qr_svg)}`}
              alt="QR code for your authenticator app. The same key is shown as text below."
              width={180}
              height={180}
              className="u-background-white u-padding-8px"
            />
          )}
          <p>Key: <code className="u-word-break-break-all">{setup.secret}</code></p>
          <p className="muted">
            Keep a copy of this key somewhere safe. If you lose your phone, you need it to set up the app again.
          </p>
          <p>2. Enter your password and the code the app shows.</p>
        </div>
      )}
      {(enabled || setup) && (
        <form onSubmit={submit}>
          <div className="field">
            <label htmlFor="totp-password">Password<RequiredMark /></label>
            <input id="totp-password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="totp-code">6-digit code<RequiredMark /></label>
            <input id="totp-code" type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={16} required value={code} onChange={(e) => setCode(e.target.value)} />
          </div>
          <BusyButton type="submit" className={`btn ${enabled ? 'danger' : 'primary'}`} busy={busy}>
            {enabled ? 'Turn Off Two-Factor Sign-In' : 'Turn On Two-Factor Sign-In'}
          </BusyButton>
        </form>
      )}
      {error && <div className="error-msg" role="alert">{error}</div>}
    </div>
  );
}
