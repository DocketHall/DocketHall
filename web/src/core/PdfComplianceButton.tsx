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

import React, { useId, useState } from 'react';
import type { CSSProperties } from 'react';
import { api } from './api.js';
import type { loadKnownContact } from './contactPrefill.js';
import BusyButton from './BusyButton.jsx';
import ModalDialog from './ModalDialog.jsx';
import PdfExportChecklist from './PdfExportChecklist.jsx';
import PersonChecks from './PersonChecks.jsx';
import RequestAccessibleVersionButton from './RequestAccessibleVersionButton.jsx';
import { useToast } from './toast.jsx';

/** The answer of an accessibility check (api/app/pdf_accessibility/). */
interface PdfReport {
  filename?: string;
  page_count: number;
  summary: string;
  checks?: { id: string; label: string; status: string; detail: string }[];
}

interface PdfComplianceButtonProps {
  url: string;
  title?: string;
  label?: string;
  className?: string;
  style?: CSSProperties;
  me?: Parameters<typeof loadKnownContact>[0];
}

function statusBadge(status: string) {
  if (status === 'pass') return <span className="badge active">PASS</span>;
  if (status === 'warn') return <span className="badge draft">WARN</span>;
  return <span className="badge disabled">FAIL</span>;
}

/** The address of the document itself, given the address of its accessibility check. */
function documentUrlFor(checkUrl: string) {
  const [path, query] = String(checkUrl || '').split('?');
  const base = path.replace(/\/compliance$/, '');
  const full = base.endsWith('.pdf') ? base : `${base}/download`;
  return query ? `${full}?${query}` : full;
}

export default function PdfComplianceButton({
  url,
  title = 'PDF Document',
  label = 'Check PDF',
  className = 'btn sm',
  style = undefined,
  me = null,
}: PdfComplianceButtonProps) {
  const showToast = useToast();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<PdfReport | null>(null);
  const titleId = useId();

  const runCheck = async () => {
    setBusy(true);
    try {
      const data = await api<PdfReport>(url);
      setResult(data);
    } catch (err) {
      showToast((err as Error).message || 'Failed to check PDF compliance', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <BusyButton
        className={className}
        style={style}
        busy={busy}
        onClick={runCheck}
        aria-label={`${label}: ${title}`}
        title={`Run automatic accessibility checks (${title})`}
      >
        {busy ? 'Checking…' : label}
      </BusyButton>

      {result && (
        <ModalDialog
          className="modal-backdrop"
          ariaLabelledBy={titleId}
          onClose={() => setResult(null)}
        >
          <div className="modal-card md">
            <div className="between gap-below">
              <h2 id={titleId} className="flush">PDF Accessibility Check</h2>
              <span className={`badge ${result.summary === 'Non-Compliant' ? 'disabled' : 'draft'}`}>
                {result.summary}
              </span>
            </div>
            <div className="muted small-text gap-below">
              <strong>{result.filename || title}</strong> &middot; {result.page_count} {result.page_count === 1 ? 'page' : 'pages'}
            </div>
            <p className="small-text gap-below-sm flush-top">
              Automatic checks cannot prove a document is accessible. A person still has to review it.
            </p>
            <PersonChecks />
            <div role="region" aria-label="Check results" tabIndex={0} className="stack-md scroll-y">
              {(result.checks || []).map((c) => {
                const borderLeft = c.status === 'fail' ? '4px solid var(--cd-red-600)' : (c.status === 'warn' ? '4px solid var(--cd-amber-600)' : '4px solid var(--cd-green-600)');
                const bg = c.status === 'fail' ? 'var(--cd-red-50)' : (c.status === 'warn' ? 'var(--cd-amber-50)' : 'var(--cd-slate-50)');
                return (
                  <div
                    key={c.id}
                    style={{
                      border: '1px solid var(--cd-steel-line)',
                      borderLeft,
                      borderRadius: 6,
                      padding: '.55rem .7rem',
                      background: bg,
                    }}
                  >
                    <div className="between label-line">
                      <strong className="small-text">{c.label}</strong>
                      {statusBadge(c.status)}
                    </div>
                    <div className="muted-small">{c.detail}</div>
                  </div>
                );
              })}
            </div>
            <div className="gap-above">
              <PdfExportChecklist />
            </div>
            <div className="modal-footer justify-between">
              <RequestAccessibleVersionButton documentTitle={result.filename || title} documentUrl={documentUrlFor(url)} me={me} />
              <button type="button" className="btn primary" onClick={() => setResult(null)}>
                Close
              </button>
            </div>
          </div>
        </ModalDialog>
      )}
    </>
  );
}
