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
    <form onSubmit={handleCsvUpload} className="card u-p-100 u-display-grid u-gap-75">
      <FormError error={uploadError} />
      <div className="u-display-flex u-justify-space-between u-items-center u-wrap-wrap u-gap-50">
        <div>
          <h2 className="u-m-0">Upload CSV to Generate Utility Bills</h2>
          <p className="u-m-p25rem-0-0 u-fs-85 u-text-slate-600">
            Upload a CSV of customer meter readings. Charges are calculated from your saved Water & Sewer Rates, saved as payable bills, and compiled into a combined multi-page PDF.
          </p>
        </div>
        <a className="btn sm" href="/api/utilities/csv-template" download>
          Download CSV Template
        </a>
      </div>
      <div className="u-display-flex u-gap-75 u-items-center u-wrap-wrap">
        <input aria-label="Upload meter readings CSV file" name="file" ref={csvInputRef} type="file" accept=".csv,text/csv" />
        <BusyButton type="submit" className="btn primary" busy={uploadingCsv}>
          {uploadingCsv ? 'Generating Statements…' : 'Upload CSV & Generate Bills PDF'}
        </BusyButton>
      </div>
      {batchResult && (
        <div className="u-bg-green-50 u-border-1px-solid-green-200 u-radius-8px u-p-75 u-display-flex u-justify-space-between u-items-center u-wrap-wrap u-gap-50">
          <div>
            <strong>Batch {batchResult.batch_id}:</strong> {batchResult.created_count} utility bills generated.
          </div>
          <div className="actions u-gap-40">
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
