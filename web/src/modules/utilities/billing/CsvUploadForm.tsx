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
import statementParts from './statementParts.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { UtilityViewModel } from './useUtilityActions.js';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';

export default function CsvUploadForm({ vm }: { vm: UtilityViewModel }) {
  const { handleCsvUpload, uploadError, csvInputRef, uploadingCsv, batchResult, mailingBatchId, handleMailBatch, batches, emailingBatchId, handleEmailBatch } = vm;
  const waiting = batches.find((b) => b.batch_id === batchResult?.batch_id && b.held_count > 0);
  return (
    <form onSubmit={handleCsvUpload} className="card stack">
      <FormError error={uploadError} />
      <div className="cluster-between">
        <div>
          <h2 className="card-title">Upload CSV to Generate Utility Bills</h2>
          <p className="muted subtitle">
            Upload a CSV of customer meter readings. Charges are calculated from your saved Water & Sewer Rates (or the outside rates, for accounts outside the city), saved as payable bills, and compiled into a combined multi-page PDF.
          </p>
        </div>
        <a className="btn sm" href="/api/utilities/csv-template" download>
          Download CSV Template
        </a>
      </div>
      <div className="cluster-tight">
        <label htmlFor="utility-csv-file">Meter readings CSV file</label>
        <input id="utility-csv-file" name="file" ref={csvInputRef} type="file" accept={UPLOAD_TYPES.csv} />
        <BusyButton type="submit" className="btn primary" busy={uploadingCsv}>
          {uploadingCsv ? 'Generating Statements…' : 'Upload CSV & Generate Bills PDF'}
        </BusyButton>
      </div>
      {batchResult && !batchResult.created_count && (
        <p className="flush"><strong>No bills were generated.</strong> There are no statements to download or mail.</p>
      )}
      {batchResult && batchResult.created_count > 0 && (
        <div className="box-success box-pad cluster-between">
          <div>
            <strong>Batch {batchResult.batch_id}:</strong> {batchResult.created_count} utility bills generated.
            {waiting && (
              <p className="flush">Nobody has been emailed yet. Check the statements, then select Email Residents.</p>
            )}
            {(batchResult.new_accounts?.length || 0) > 0 && (
              <p className="flush">
                New customer accounts created: {batchResult.new_accounts!.join(', ')}. Check each number. A mistyped one makes a second account.
              </p>
            )}
          </div>
          <div className="actions">
            {statementParts(safeHttpUrl(batchResult.pdf_url), batchResult.created_count).map(({ href, range }) => (
              <a key={href} className="btn sm primary" href={href} target="_blank" rel="noreferrer">
                Download Combined Statements PDF ({range ? `statements ${range}` : `${batchResult.created_count} statements`})
                <span className="sr-only"> (opens in new tab)</span>
              </a>
            ))}
            {waiting && (
              <BusyButton
                type="button"
                className="btn sm"
                busy={emailingBatchId === waiting.batch_id}
                onClick={() => handleEmailBatch(waiting)}
              >
                {emailingBatchId === waiting.batch_id ? 'Emailing…' : `Email Residents (${waiting.held_count})`}
              </BusyButton>
            )}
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
      {!!batchResult?.notes?.length && (
        <ul className="note-list" aria-label="Billed, but not as the file said">
          {batchResult.notes.map((note) => <li key={note.row}>Row {note.row} ({note.account_number}): {note.error}</li>)}
        </ul>
      )}
    </form>
  );
}
