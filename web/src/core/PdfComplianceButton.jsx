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
import { api } from './api.js';
import BusyButton from './BusyButton.jsx';
import ModalDialog from './ModalDialog.jsx';
import PdfExportChecklist from './PdfExportChecklist.jsx';
import RequestAccessibleVersionButton from './RequestAccessibleVersionButton.jsx';
import { useToast } from './toast.jsx';

function statusBadge(status) {
  if (status === 'pass') return <span className="badge active">PASS</span>;
  if (status === 'warn') return <span className="badge draft">WARN</span>;
  return <span className="badge disabled">FAIL</span>;
}

/** The address of the document itself, given the address of its accessibility check. */
function documentUrlFor(checkUrl) {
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
}) {
  const showToast = useToast();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const titleId = useId();

  const runCheck = async () => {
    setBusy(true);
    try {
      const data = await api(url);
      setResult(data);
    } catch (err) {
      showToast(err.message || 'Failed to check PDF compliance', 'error');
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
            <div className="u-display-flex u-justify-space-between u-items-center u-gap-75 u-mb-75">
              <h2 id={titleId} className="u-m-0">PDF Accessibility Check</h2>
              <span className={`badge ${result.summary === 'Non-Compliant' ? 'disabled' : 'draft'}`}>
                {result.summary}
              </span>
            </div>
            <div className="muted u-fs-86 u-mb-85">
              <strong>{result.filename || title}</strong> &middot; {result.page_count} page(s)
            </div>
            <p className="u-fs-84 u-m-0-0-p6rem">
              Automatic checks cannot prove a document is accessible. A person still has to review it.
            </p>
            <div role="region" aria-label="Check results" tabIndex={0} className="u-display-grid u-gap-50 u-maxh-55vh u-overflow-y-auto">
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
                    <div className="u-display-flex u-justify-space-between u-items-center u-gap-50 u-mb-20">
                      <strong className="u-fs-88">{c.label}</strong>
                      {statusBadge(c.status)}
                    </div>
                    <div className="u-fs-83 u-text-slate-700 u-leading-1p4">{c.detail}</div>
                  </div>
                );
              })}
            </div>
            <div className="u-mt-75">
              <PdfExportChecklist />
            </div>
            <div className="modal-footer u-justify-space-between">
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
