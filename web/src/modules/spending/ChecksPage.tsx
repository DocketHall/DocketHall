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

import { useState } from 'react';
import type { ReactNode } from 'react';
import { formatDateOnly, hasPermission } from '../../core/api.js';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import LoadError from '../../core/LoadError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import PageHeader from '../../core/PageHeader.jsx';
import Tag from '../../core/Tag.jsx';
import type { UserPayload } from '../../core/types.js';
import { useApi } from '../../core/useApi.js';
import type { ChecksComparedOut } from '../../core/apiTypes/index.js';
import ReportImport from './ReportImport.jsx';

/** "2026-10" as "October 2026". */
const monthName = (month: string) => new Date(`${month}-15T12:00:00Z`).toLocaleDateString('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' });

interface PartProps {
  title: string;
  /** What it means, and what it can be. */
  about: string;
  none: string;
  headings: string[];
  rows: ReactNode[][];
}

function Part({ title, about, none, headings, rows }: PartProps) {
  return (
    <section className="card">
      <h2>{title}</h2>
      {rows.length === 0 ? <p className="muted">{none}</p> : (
        <>
          <p>{about}</p>
          <div className="scroll-x" role="region" aria-label={`${title} (scrollable)`} tabIndex={0}>
            <DataTable aria-label={title}>
              <thead><tr>{headings.map((heading) => <th key={heading} scope="col">{heading}</th>)}</tr></thead>
              <tbody>{rows.map((cells, row) => <tr key={row}>{cells.map((cell, at) => <td key={at}>{cell}</td>)}</tr>)}</tbody>
            </DataTable>
          </div>
        </>
      )}
    </section>
  );
}

function Compared({ found }: { found: ChecksComparedOut }) {
  return (
    <>
      <p>Paid {found.paid}. Claimed {found.claimed}. The two differ by what is paid without a claim, such as payroll.</p>
      <Part
        title="Another Amount" headings={['Check', 'Vendor', 'Paid', 'Claimed', 'Claims']} none="Every check has the amount of its claims."
        about="The claims that name this check add up to something else. Look first at a check that was voided: its claim may still stand."
        rows={found.different.map((d) => [<>{d.number} {d.voided && <Tag tone="warn">Voided</Tag>}</>, d.vendor, d.paid, d.claimed, d.claims.join(', ')])}
      />
      <Part
        title="Claims Without a Check" headings={['Date', 'Claim', 'Vendor', 'Check', 'Amount']} none="Every claim has its check."
        about="The check of these claims is in no register that was imported."
        rows={found.unpaid.map((c) => [formatDateOnly(c.claimed_on), c.number, c.vendor, c.check_number || 'None', c.amount])}
      />
      <Part
        title="Missing Check Numbers" headings={['Number']} none="No number was passed over."
        about="These numbers come before a check of this month and are in no register that was imported. Ask what became of them."
        rows={found.missing.map((number) => [number])}
      />
      <Part
        title="Paid Without a Claim" headings={['Date', 'Check', 'Vendor', 'Description', 'Amount']} none="Every check has a claim."
        about="Payroll and the payments that go with it are usually here. Anything else should have a claim."
        rows={found.without_claim.map((p) => [formatDateOnly(p.paid_on), p.number, p.vendor, p.description, p.amount])}
      />
    </>
  );
}

/** What was paid, compared with what was claimed. */
export default function ChecksPage({ me }: { me?: UserPayload | null }) {
  const [month, setMonth] = useState('');
  const { data: found, error, loading, reload } = useApi<ChecksComparedOut>(`/api/spending/payments/compared?${new URLSearchParams({ month })}`);
  return (
    <div className="stack-lg">
      <PageHeader title="Checks Compared" subtitle="What was paid, from the register of your accounting program, beside the claims. Nothing is paid here." />
      {hasPermission(me, 'spending.manage') && (
        <ReportImport
          address="/api/spending/payments/import" label="Disbursements Register (PDF)" action="Import Register" noun="payment"
          hint="The Disbursements Register report of CTAS, or a meeting packet that has it." onImported={() => void reload()}
        />
      )}
      {error && <LoadError message={error} onRetry={reload} />}
      {loading && <LoadingSkeleton variant="table" label="Comparing checks…" />}
      {found && found.months.length === 0 && <EmptyState>No register was imported yet.</EmptyState>}
      {found && found.months.length > 0 && (
        <>
          <label className="cluster-center">
            Month
            <select className="input fit-width" value={found.month} onChange={(e) => setMonth(e.target.value)}>
              {found.months.map((m) => <option key={m} value={m}>{monthName(m)}</option>)}
            </select>
          </label>
          <Compared found={found} />
        </>
      )}
    </div>
  );
}
