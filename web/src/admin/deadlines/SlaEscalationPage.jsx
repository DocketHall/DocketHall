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

import React, { useCallback, useState } from 'react';
import { handleTabListKeyDown, tabAttrs, tabPanelAttrs } from '../../core/a11y.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { api, formatDateOnly } from '../../core/api.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import BusyButton from '../../core/BusyButton.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useLoad } from '../../core/useLoad.js';
import { validationError } from '../../core/http.js';
import { guardNavigation, useUnsavedChanges } from '../../core/unsavedChanges.js';
import SlaRuleForm from './SlaRuleForm.jsx';

const SLA_TABS = ['alerts', 'rules'];
const SLA_EVENTS = [
  {
    key: 'sla_digest',
    label: 'Daily escalation digest',
    description: 'One daily summary of every overdue and approaching item. Sent by email only.',
  },
];

const RULE_FIELDS = ['target_days', 'warning_days', 'escalation_email', 'auto_escalate', 'enabled'];
const sameRule = (a, b) => RULE_FIELDS.every((k) => String(a[k] ?? '').trim() === String(b[k] ?? '').trim());

/** `Number('')` is 0, which for the warning window is a value the server accepts. */
function blankDays(rule) {
  const blank = [['target_days', 'Enter the target in days.'], ['warning_days', 'Enter how many days before the target to warn. Use 0 for no early warning.']]
    .filter(([key]) => String(rule[key] ?? '').trim() === '');
  return blank.length ? validationError(blank.map(([key, msg]) => ({ loc: ['body', key], msg }))) : null;
}

export default function SlaEscalationPage({ onNavigate, initialTab = '' }) {
  const [tab, setTab] = useUrlTab('sla-rules', SLA_TABS, 'alerts', initialTab);
  usePageTitle({ alerts: 'Overdue Alerts', rules: 'SLA Rules' }[tab]);
  const [rules, setRules] = useState([]);
  const [savedRules, setSavedRules] = useState([]);
  const [ruleErrors, setRuleErrors] = useState(/** @type {Record<string, any>} */ ({}));
  const [alertsData, setAlertsData] = useState({ summary: { total: 0, overdue: 0, warning: 0, by_rule: {} }, alerts: [] });
  const [filterSeverity, setFilterSeverity] = useState('all');
  const [savingKey, setSavingKey] = useState('');
  const [runningDigest, setRunningDigest] = useState(false);
  const toast = useToast();

  const fetchAll = useCallback(async () => {
    const [rRes, aRes] = await Promise.all([
      api('/api/sla/rules'),
      api('/api/sla/alerts'),
    ]);
    setRules(rRes.rules || []);
    setSavedRules(rRes.rules || []);
    setRuleErrors({});
    setAlertsData(aRes || { summary: { total: 0, overdue: 0, warning: 0, by_rule: {} }, alerts: [] });
  }, []);
  const { loading, loadError, reload: loadAll } = useLoad(fetchAll, 'Failed to load SLA rules');

  // The rules are kept while the Active Alerts tab is shown.
  useUnsavedChanges(
    rules.some((r) => !sameRule(r, savedRules.find((s) => s.rule_key === r.rule_key) || {})),
    { within: '/app/sla-rules', discard: () => setRules(savedRules) },
  );

  function updateLocalRule(ruleKey, patch) {
    setRules((prev) => prev.map((r) => (r.rule_key === ruleKey ? { ...r, ...patch } : r)));
  }

  async function saveRule(rule) {
    const problem = blankDays(rule);
    setRuleErrors((prev) => ({ ...prev, [rule.rule_key]: problem }));
    if (problem) return;
    setSavingKey(rule.rule_key);
    try {
      const updated = await api(`/api/sla/rules/${rule.rule_key}`, {
        method: 'PATCH',
        body: JSON.stringify({
          target_days: Number(rule.target_days),
          warning_days: Number(rule.warning_days),
          escalation_email: rule.escalation_email || '',
          auto_escalate: !!rule.auto_escalate,
          enabled: !!rule.enabled,
        }),
      });
      updateLocalRule(rule.rule_key, updated);
      setSavedRules((prev) => prev.map((r) => (r.rule_key === rule.rule_key ? { ...r, ...updated } : r)));
      toast(`Saved ${rule.label}`);
    } catch (e) {
      setRuleErrors((prev) => ({ ...prev, [rule.rule_key]: e }));
      return;
    } finally {
      setSavingKey('');
    }
    try {
      setAlertsData(await api('/api/sla/alerts'));
    } catch (e) {
      toast(`The rule was saved, but the alerts could not be refreshed: ${e.message}`, 'error');
    }
  }

  async function runDigestNow() {
    setRunningDigest(true);
    try {
      const res = await api('/api/sla/run-digest', { method: 'POST' });
      if (res.sent) {
        toast(`Escalation digest queued for ${res.recipient_count} recipient(s) (${res.overdue_count} overdue, ${res.warning_count} approaching)`);
      } else if (res.overdue_count || res.warning_count) {
        toast('No email was sent. Set up outgoing email, then add an escalation email to an auto-escalate rule or choose digest recipients under SLA Rules.', 'error');
      } else {
        toast('No active SLA alerts to escalate');
      }
    } catch (e) {
      toast(e.message || 'Digest failed', 'error');
    } finally {
      setRunningDigest(false);
    }
  }

  const summary = alertsData.summary || { total: 0, overdue: 0, warning: 0 };
  const filteredAlerts = (alertsData.alerts || []).filter((a) => (
    filterSeverity === 'all' ? true : a.severity === filterSeverity
  ));

  return (
    <section id="section-sla-rules">
      <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>SLA &amp; Escalations</h1>
          <p className="muted" style={{ margin: '.2rem 0 0' }}>
            Configure statutory &amp; target resolution clocks for FOIA requests, 311/complaints, and permit reviews. All targets count calendar days.
          </p>
        </div>
        <div className="actions">
          <BusyButton type="button" className="btn sm" onClick={() => guardNavigation(loadAll)} busy={loading}>Refresh</BusyButton>
          <BusyButton type="button" className="btn sm primary" onClick={runDigestNow} busy={runningDigest}>
            {runningDigest ? 'Sending…' : 'Send Escalation Digest Now'}
          </BusyButton>
        </div>
      </div>

      {loadError && (
        <div className="error-msg" role="alert" style={{ marginBottom: '1rem' }}>
          {loadError} <button type="button" className="btn sm" onClick={loadAll}>Try again</button>
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '.75rem', marginBottom: '1rem' }}>
        <div className="card" style={{ margin: 0 }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Total Flagged Items</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{summary.total}</div>
        </div>
        <div className="card" style={{ margin: 0, borderColor: summary.overdue > 0 ? 'var(--cd-red-300)' : undefined }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Overdue</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700, color: summary.overdue > 0 ? 'var(--cd-red-600)' : undefined }}>
            {summary.overdue}
          </div>
        </div>
        <div className="card" style={{ margin: 0, borderColor: summary.warning > 0 ? 'var(--cd-amber-300)' : undefined }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Approaching Deadline</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700, color: summary.warning > 0 ? 'var(--cd-amber-700)' : undefined }}>
            {summary.warning}
          </div>
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="SLA and escalation sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'alerts'} {...tabAttrs('sla', 'alerts', tab)} tabIndex={tab === 'alerts' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'alerts' ? ' active' : ''}`}
          onClick={() => setTab('alerts')}
          style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem' }}
        >
          <span>Active Alerts</span>
          {summary.total > 0 && (
            <span className="badge" style={{ background: summary.overdue > 0 ? 'var(--cd-red-100)' : 'var(--cd-amber-100)', color: summary.overdue > 0 ? 'var(--cd-red-800)' : 'var(--cd-amber-800)' }}>
              {summary.total}
            </span>
          )}
        </button>
        <button role="tab" aria-selected={tab === 'rules'} {...tabAttrs('sla', 'rules', tab)} tabIndex={tab === 'rules' ? 0 : -1} type="button" className={`btn sm${tab === 'rules' ? ' active' : ''}`} onClick={() => setTab('rules')}>
          SLA Rules ({rules.length})
        </button>
      </div>
      <div {...tabPanelAttrs('sla', tab)}>

      {tab === 'rules' && (
      <div className="card" style={{ marginBottom: '1rem' }}>
        <h2 style={{ marginTop: 0 }}>Configured SLA Rules</h2>
        {loading ? (
          <LoadingSkeleton variant="table" label="Loading SLA rules…" />
        ) : (
          <div style={{ display: 'grid', gap: '.85rem' }}>
            {rules.map((r) => (
              <SlaRuleForm
                key={r.rule_key}
                rule={r}
                error={ruleErrors[r.rule_key]}
                saving={savingKey === r.rule_key}
                onChange={(patch) => updateLocalRule(r.rule_key, patch)}
                onSave={() => saveRule(r)}
              />
            ))}
          </div>
        )}
      </div>
      )}

      {tab === 'rules' && (
        <ModuleNotificationsCard moduleId="sla" title="Digest Recipients" events={SLA_EVENTS} />
      )}

      {tab === 'alerts' && (
      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <h2 style={{ margin: 0 }}>Active Overdue &amp; Approaching Items ({filteredAlerts.length})</h2>
          <select
            aria-label="Filter SLA alerts"
            value={filterSeverity}
            onChange={(e) => setFilterSeverity(e.target.value)}
            style={{ width: 'auto' }}
          >
            <option value="all">All Flagged ({summary.total})</option>
            <option value="overdue">Overdue Only ({summary.overdue})</option>
            <option value="warning">Approaching Only ({summary.warning})</option>
          </select>
        </div>
        {!filteredAlerts.length ? (
          !loadError && <p className="muted" style={{ margin: 0 }}>All open items are currently within SLA thresholds.</p>
        ) : (
          <div role="region" tabIndex={0} aria-label="Active Overdue & Approaching Items" style={{ overflowX: 'auto' }}>
          <table className="responsive-cards" aria-label="Active Overdue & Approaching Items">
            <thead>
              <tr>
                <th scope="col">Reference</th>
                <th scope="col">Module</th>
                <th scope="col">Subject / Property</th>
                <th scope="col">Status</th>
                <th scope="col">Due Date</th>
                <th scope="col">SLA State</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {filteredAlerts.map((a) => (
                <tr key={`${a.rule_key}-${a.record_id}`}>
                  <td data-label="Reference"><strong>{a.reference}</strong></td>
                  <td data-label="Module">{a.module_id}</td>
                  <td data-label="Subject / Property">
                    <div>{a.title}</div>
                    <div className="muted" style={{ fontSize: '.8rem' }}>{a.detail}</div>
                  </td>
                  <td data-label="Status"><StatusBadge status={a.status} /></td>
                  <td data-label="Due Date">{formatDateOnly(a.due_date)}</td>
                  <td data-label="SLA State">
                    {a.severity === 'overdue' ? (
                      <span className="badge disabled">Overdue ({Math.abs(a.days_remaining)}d)</span>
                    ) : (
                      <span className="badge draft">Due in {a.days_remaining}d</span>
                    )}
                  </td>
                  <td data-label="Actions">
                    <button type="button" className="btn sm" aria-label={`Open ${a.title || a.label || a.reference || 'overdue item'}`} onClick={() => onNavigate?.(a.link_hash)}>
                      Open
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        )}
      </div>
      )}
      </div>
    </section>
  );
}
