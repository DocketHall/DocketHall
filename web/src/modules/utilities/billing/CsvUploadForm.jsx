/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import ImportErrors from '../../../core/ImportErrors.jsx';
import { safeHttpUrl } from '../../../core/safeUrl.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';

export default function CsvUploadForm({ vm }) {
  const { handleCsvUpload, uploadError, csvInputRef, uploadingCsv, batchResult, mailingBatchId, handleMailBatch } = vm;
  return (
    <form onSubmit={handleCsvUpload} className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
      <FormError error={uploadError} />
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>Upload CSV to Generate Utility Bills</h2>
          <p style={{ margin: '.25rem 0 0', fontSize: '.85rem', color: 'var(--cd-slate-600)' }}>
            Upload a CSV of customer meter readings. Charges are calculated from your saved Water & Sewer Rates, saved as payable bills, and compiled into a combined multi-page PDF.
          </p>
        </div>
        <a className="btn sm" href="/api/utilities/csv-template" download>
          Download CSV Template
        </a>
      </div>
      <div style={{ display: 'flex', gap: '.75rem', alignItems: 'center', flexWrap: 'wrap' }}>
        <input aria-label="Upload meter readings CSV file" name="file" ref={csvInputRef} type="file" accept=".csv,text/csv" />
        <BusyButton type="submit" className="btn primary" busy={uploadingCsv}>
          {uploadingCsv ? 'Generating Statements…' : 'Upload CSV & Generate Bills PDF'}
        </BusyButton>
      </div>
      {batchResult && (
        <div style={{ background: 'var(--cd-green-50)', border: '1px solid var(--cd-green-200)', borderRadius: '8px', padding: '.75rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem' }}>
          <div>
            <strong>Batch {batchResult.batch_id}:</strong> {batchResult.created_count} utility bills generated.
          </div>
          <div className="actions" style={{ gap: '.4rem' }}>
            <a className="btn sm primary" href={safeHttpUrl(batchResult.pdf_url) || '#'} target="_blank" rel="noreferrer">
              Download Combined Statements PDF ({batchResult.created_count} pages)
            <span className="sr-only"> (opens in new tab)</span></a>
            <BusyButton
              type="button"
              className="btn sm"
              busy={mailingBatchId === batchResult.batch_id}
              onClick={() => handleMailBatch(batchResult.batch_id)}
            >
              {mailingBatchId === batchResult.batch_id ? 'Mailing…' : 'Send via Mail Service'}
            </BusyButton>
          </div>
        </div>
      )}
      <ImportErrors errors={batchResult?.errors} />
    </form>
  );
}
