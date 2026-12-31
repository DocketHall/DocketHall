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

import { changedFields } from '../../core/formFields.js';
import React, { useState } from 'react';
import { tabPanelAttrs } from '../../core/a11y.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { api } from '../../core/api.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import BusyButton from '../../core/BusyButton.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { mailIsSetUp } from '../../core/mailStatus.js';
import { listOf, together } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import { validationError } from '../../core/http.js';
import { guardNavigation, useUnsavedChanges } from '../../core/unsavedChanges.js';
import SlaSummaryCards from './SlaSummaryCards.jsx';
import SlaRuleForm from './SlaRuleForm.jsx';
import SlaTabs from './SlaTabs.jsx';
import LoadError from '../../core/LoadError.jsx';
import SlaAlertsCard from './SlaAlertsCard.jsx';
import type { SlaRule } from './types.js';
import { counted } from '../../core/words.js';
import type { DeadlineAlertsOut, DeadlineRuleOut, DeadlineRulesOut, DigestRunOut } from '../../core/apiTypes/index.js';

const SLA_TABS = ['alerts', 'rules'];
const SLA_EVENTS = [
  {
    key: 'sla_digest',
    label: 'Daily escalation digest',
    description: 'One daily summary of every overdue and approaching item. Sent by email only.',
  },
];

const RULE_FIELDS: (keyof SlaRule)[] = ['target_days', 'warning_days', 'escalation_email', 'auto_escalate', 'enabled'];
const sameRule = (a: SlaRule, b: Partial<SlaRule>) => RULE_FIELDS.every((k) => String(a[k] ?? '').trim() === String(b[k] ?? '').trim());

const rulePayload = (rule: SlaRule) => ({
  target_days: Number(rule.target_days),
  warning_days: Number(rule.warning_days),
  escalation_email: rule.escalation_email || '',
  auto_escalate: !!rule.auto_escalate,
  enabled: !!rule.enabled,
});

/** `Number('')` is 0, which for the warning window is a value the server accepts. */
function blankDays(rule: SlaRule) {
  const fields: ['target_days' | 'warning_days', string][] = [['target_days', 'Enter the target in days.'], ['warning_days', 'Enter how many days before the target to warn. Use 0 for no early warning.']];
  const blank = fields
    .filter(([key]) => String(rule[key] ?? '').trim() === '');
  return blank.length ? validationError(blank.map(([key, msg]) => ({ loc: ['body', key], msg }))) : null;
}

/** What was typed into a rule and not saved, and the rule as it was when the person began. */
interface RuleEdit {
  opened: SlaRule;
  typed: Partial<SlaRule>;
}

const NO_ALERTS = { total: 0, overdue: 0, warning: 0, by_rule: {} };
const WHEN_FAILED = { fallback: 'Failed to load SLA rules' };

const TAB_TITLES: Record<string, string> = { alerts: 'Overdue Alerts', rules: 'SLA Rules' };

interface SlaEscalationPageProps {
  onNavigate?: (hash: string) => void;
  initialTab?: string;
}

export default function SlaEscalationPage({ onNavigate, initialTab = '' }: SlaEscalationPageProps) {
  const [tab, setTab] = useUrlTab('sla-rules', SLA_TABS, 'alerts', initialTab);
  usePageTitle(TAB_TITLES[tab]);
  const loadedRules = useApi<DeadlineRulesOut>('/api/sla/rules', WHEN_FAILED);
  const loadedAlerts = useApi<DeadlineAlertsOut>('/api/sla/alerts', WHEN_FAILED);
  const { loading, error: loadError, reload: tryAgain } = together(loadedRules, loadedAlerts);
  const savedRules: SlaRule[] = listOf(loadedRules.data?.rules);
  // The edits are kept while the Active Alerts tab is shown.
  const [edits, setEdits] = useState<Record<string, RuleEdit>>({});
  const rules = savedRules.map((r) => ({ ...r, ...edits[r.rule_key]?.typed }));
  const [ruleErrors, setRuleErrors] = useState<Record<string, unknown>>({});
  const [filterSeverity, setFilterSeverity] = useState('all');
  const [savingKey, setSavingKey] = useState('');
  const [runningDigest, setRunningDigest] = useState(false);
  const toast = useToast();

  const loadAll = () => {
    setEdits({});
    setRuleErrors({});
    void loadedRules.reload();
    void loadedAlerts.reload();
  };

  useUnsavedChanges(
    rules.some((r, i) => !sameRule(r, savedRules[i])),
    { within: '/app/sla-rules', discard: () => setEdits({}) },
  );

  function typeInRule(saved: SlaRule, patch: Partial<SlaRule>) {
    setEdits((prev) => {
      const { opened = saved, typed = {} } = prev[saved.rule_key] ?? {};
      return { ...prev, [saved.rule_key]: { opened, typed: { ...typed, ...patch } } };
    });
  }

  async function saveRule(rule: SlaRule) {
    const problem = blankDays(rule);
    setRuleErrors((prev) => ({ ...prev, [rule.rule_key]: problem }));
    if (problem) return;
    setSavingKey(rule.rule_key);
    try {
      const edit = edits[rule.rule_key];
      const opened = edit?.opened ?? rule;
      const updated = await api<DeadlineRuleOut>(`/api/sla/rules/${rule.rule_key}`, {
        method: 'PATCH',
        body: JSON.stringify(changedFields(rulePayload({ ...opened, ...edit?.typed }), rulePayload(opened))),
        opened,
      });
      loadedRules.change((now) => ({ ...now, rules: now.rules.map((r) => (r.rule_key === rule.rule_key ? { ...r, ...updated } : r)) }));
      setEdits(({ [rule.rule_key]: latest, ...others }) => (
        // What was typed while the request ran now changes what was just saved.
        latest && latest !== edit ? { ...others, [rule.rule_key]: { opened: updated, typed: latest.typed } } : others
      ));
      toast(`Saved ${rule.label}`);
    } catch (e) {
      setRuleErrors((prev) => ({ ...prev, [rule.rule_key]: e }));
      return;
    } finally {
      setSavingKey('');
    }
    try {
      // Asked for here, not with refresh(), to say that the rule itself was saved when this fails.
      const alerts = await api<DeadlineAlertsOut>('/api/sla/alerts');
      loadedAlerts.change(() => alerts);
    } catch (e) {
      toast(`The rule was saved, but the alerts could not be refreshed: ${(e as Error).message}`, 'error');
    }
  }

  async function runDigestNow() {
    setRunningDigest(true);
    try {
      const res = await api<DigestRunOut>('/api/sla/run-digest', { method: 'POST' });
      if (res.sent) {
        toast(`Escalation digest queued for ${counted(res.recipient_count, 'recipient')} (${res.overdue_count} overdue, ${res.warning_count} approaching)`);
      } else if (res.overdue_count || res.warning_count) {
        toast(await mailIsSetUp() === false
          ? 'No email was sent, because outgoing email is not set up.'
          : 'No email was sent, because nobody is chosen to get the digest. Choose digest recipients under SLA Rules, or add an escalation email to a rule that escalates automatically.', 'error');
      } else {
        toast('No active SLA alerts to escalate');
      }
    } catch (e) {
      toast((e as Error).message || 'Digest failed', 'error');
    } finally {
      setRunningDigest(false);
    }
  }

  const summary = loadedAlerts.data?.summary || NO_ALERTS;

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
          <BusyButton type="button" className="btn sm" onClick={() => guardNavigation(loadAll)} busy={loadedRules.asking || loadedAlerts.asking}>Refresh</BusyButton>
          <BusyButton type="button" className="btn sm primary" onClick={runDigestNow} busy={runningDigest}>
            {runningDigest ? 'Sending…' : 'Send Escalation Digest Now'}
          </BusyButton>
        </div>
      </div>

      {loadError && (
        <LoadError message={loadError} onRetry={tryAgain} />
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
            {rules.map((r, i) => (
              <SlaRuleForm
                key={r.rule_key}
                rule={r}
                error={ruleErrors[r.rule_key]}
                saving={savingKey === r.rule_key}
                onChange={(patch) => typeInRule(savedRules[i], patch)}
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
        alerts={listOf(loadedAlerts.data?.alerts)}
        filterSeverity={filterSeverity}
        setFilterSeverity={setFilterSeverity}
        loadError={loadError}
        onNavigate={onNavigate}
      />
      )}
      </div>
    </section>
  );
}
