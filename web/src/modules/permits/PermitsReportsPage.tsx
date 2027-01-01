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

import { api } from '../../core/api.js';
import LoadError from '../../core/LoadError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import SummaryCards from './reports/SummaryCards.jsx';
import InspectorFeeReport from './reports/InspectorFeeReport.jsx';
import AssessorLog from './reports/AssessorLog.jsx';
import InspectionSummary from './reports/InspectionSummary.jsx';
import MailOffNote from '../../core/MailOffNote.jsx';
import { mailIsSetUp } from '../../core/mailStatus.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import type { DigestSentOut, PermitReportSummaryOut } from '../../core/apiTypes/index.js';

export default function PermitsReportsPage({ onNavigate }: { onNavigate: (section: string) => void }) {
  const keepRef = useKeepFocus();
  const showToast = useToast();
  const { data, loading, error: loadError, reload: load } = useApi<PermitReportSummaryOut>('/api/permits/reports/summary', { fallback: 'The report could not be loaded.' });

  if (loadError) {
    return (
      <section ref={keepRef} id="section-permits-reports">
        <LoadError message={loadError} onRetry={load} busy={loading} />
      </section>
    );
  }

  if (loading || !data) {
    return (
      <section ref={keepRef} id="section-permits-reports">
        <div className="card"><LoadingSkeleton variant="table" label="Loading operational & revenue dashboard…" /></div>
      </section>
    );
  }

  return (
    <section ref={keepRef} id="section-permits-reports">
      <div className="between page-heading report-heading">
        <div>
          <h1>Reports &amp; Revenue</h1>
          <p className="muted">
            Real-time metrics across Permitting, Fee &amp; Escrow Revenue, Inspections, Contractor Licensing, Recurring Compliance, and Code Enforcement.
          </p>
        </div>
        <div className="actions">
          <button type="button" className="btn sm" onClick={load}>Refresh</button>
          <button
            type="button"
            className="btn sm"
            onClick={async () => {
              try {
                const res = await api<DigestSentOut>('/api/permits/reports/send-daily-digest', { method: 'POST' });
                if (res.sent) showToast('Daily compliance digest sent to staff recipients', 'ok');
                else if (res.items) {
                  showToast(await mailIsSetUp() === false
                    ? 'The digest was not sent, because outgoing email is not set up.'
                    : 'The digest was not sent, because nobody is chosen to get permit emails. Choose them under Permit Preferences, Email Notifications.', 'error');
                }
                else showToast('No overdue/expiring items to report', 'ok');
              } catch (err) {
                showToast((err as Error).message, 'error'); // api() rejects with an Error
              }
            }}
          >
            Send Daily Digest Now
          </button>
          <a className="btn sm primary" href="/api/permits/reports/summary.csv" download="dockethall-operational-report.csv">
            Export Report CSV
          </a>
        </div>
      </div>

      <MailOffNote>the daily digest cannot be sent.</MailOffNote>

      <SummaryCards data={data} onNavigate={onNavigate} />

      <InspectorFeeReport />

      <AssessorLog />

      <InspectionSummary />
    </section>
  );
}
