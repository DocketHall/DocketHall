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
import { tabPanelAttrs } from '../../core/a11y.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { api } from '../../core/api.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import BusyButton from '../../core/BusyButton.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useLoad } from '../../core/useLoad.js';
import { validationError } from '../../core/http.js';
import { guardNavigation, useUnsavedChanges } from '../../core/unsavedChanges.js';
import SlaSummaryCards from './SlaSummaryCards.jsx';
import SlaRuleForm from './SlaRuleForm.jsx';
import SlaTabs from './SlaTabs.jsx';
import LoadError from '../../core/LoadError.jsx';
import SlaAlertsCard from './SlaAlertsCard.jsx';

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
      <div className="between gap-below">
        <div>
          <h1 className="flush">SLA &amp; Escalations</h1>
          <p className="muted subtitle">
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
        <LoadError message={loadError} onRetry={loadAll} />
      )}

      <SlaSummaryCards summary={summary} />

      <SlaTabs tab={tab} setTab={setTab} summary={summary} rules={rules} />
      <div {...tabPanelAttrs('sla', tab)}>

      {tab === 'rules' && (
      <div className="card">
        <h2>Configured SLA Rules</h2>
        {loading ? (
          <LoadingSkeleton variant="table" label="Loading SLA rules…" />
        ) : (
          <div className="stack">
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
      <SlaAlertsCard
        filteredAlerts={filteredAlerts}
        filterSeverity={filterSeverity}
        setFilterSeverity={setFilterSeverity}
        summary={summary}
        loadError={loadError}
        onNavigate={onNavigate}
      />
      )}
      </div>
    </section>
  );
}
