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

import React, { useState } from 'react';
import { tabPanelAttrs } from '../../core/a11y.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { api } from '../../core/api.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useToast } from '../../core/toast.jsx';
import { useTab } from '../../core/address.js';
import BusyButton from '../../core/BusyButton.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { mailIsSetUp } from '../../core/mailStatus.js';
import { listOf, together } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import { guardNavigation } from '../../core/unsavedChanges.js';
import SlaSummaryCards from './SlaSummaryCards.jsx';
import SlaRuleForm from './SlaRuleForm.jsx';
import SlaTabs from './SlaTabs.jsx';
import Kept from '../../core/Kept.jsx';
import LoadError from '../../core/LoadError.jsx';
import SlaAlertsCard from './SlaAlertsCard.jsx';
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

const NO_ALERTS = { total: 0, overdue: 0, warning: 0, by_rule: {} };
const WHEN_FAILED = { fallback: 'Failed to load SLA rules' };

const TAB_TITLES: Record<string, string> = { alerts: 'Overdue Alerts', rules: 'SLA Rules' };

interface SlaEscalationPageProps {
  onNavigate?: (hash: string) => void;
}

export default function SlaEscalationPage({ onNavigate }: SlaEscalationPageProps) {
  const [tab, setTab] = useTab('sla-rules', SLA_TABS);
  usePageTitle(TAB_TITLES[tab]);
  const loadedRules = useApi<DeadlineRulesOut>('/api/sla/rules', WHEN_FAILED);
  const loadedAlerts = useApi<DeadlineAlertsOut>('/api/sla/alerts', WHEN_FAILED);
  const { loading, error: loadError, reload: tryAgain } = together(loadedRules, loadedAlerts);
  const rules = listOf(loadedRules.data?.rules);
  const [filterSeverity, setFilterSeverity] = useState('all');
  const [runningDigest, setRunningDigest] = useState(false);
  const toast = useToast();

  const loadAll = () => {
    void loadedRules.reload();
    void loadedAlerts.reload();
  };

  async function onRuleSaved(updated: DeadlineRuleOut) {
    loadedRules.change((now) => ({ ...now, rules: now.rules.map((r) => (r.rule_key === updated.rule_key ? { ...r, ...updated } : r)) }));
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

      <Kept shown={tab === 'rules'}>
      <div className="card">
        <h2>Configured SLA Rules</h2>
        {loading ? (
          <LoadingSkeleton variant="table" label="Loading SLA rules…" />
        ) : (
          <div className="stack">
            {rules.map((r) => <SlaRuleForm key={r.rule_key} rule={r} onSaved={onRuleSaved} />)}
          </div>
        )}
      </div>
      </Kept>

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
