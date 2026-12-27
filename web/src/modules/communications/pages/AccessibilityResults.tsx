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
import React, { useEffect, useState } from 'react';
import { publicFetch } from '../../../core/publicFetch.js';
import Tag from '../../../core/Tag.jsx';
import type { Tone } from '../../../core/Tag.jsx';
import DataTable from '../../../core/DataTable.jsx';
import LoadError from '../../../core/LoadError.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import { formatDateOnly } from '../../../core/format.js';
import { counted } from '../../../core/words.js';

interface PdfCriterion {
  id: string;
  title: string;
  level: string;
  new_in_2_2: boolean;
  result: string;
  note: string;
}

interface Criterion extends PdfCriterion {
  tested: string[];
  places: number;
}

interface PdfTestResults {
  tested_on: string;
  kinds: string[];
  criteria: PdfCriterion[];
}

/** What GET /api/pages/public/accessibility-results sends. */
interface Results {
  criteria: Criterion[];
  pdf: PdfTestResults;
}

const sentence = (words: string) => words.charAt(0).toUpperCase() + words.slice(1);
const TONES: Partial<Record<string, Tone>> = { Passed: 'ok', 'Did not pass': 'danger', 'Not tested': 'warn' };

const Badge = ({ result }: { result: string }) => <Tag tone={TONES[result]} className="nowrap">{result}</Tag>;

/** The PDFs that DocketHall makes are tested apart from its screens, so they have their own table. */
function PdfResults({ pdf }: { pdf: PdfTestResults }) {
  return (
    <>
      <h3 id="pdf-accessibility-results">Test Results for the PDF Files This Software Makes</h3>
      <p>Results put together on {formatDateOnly(pdf.tested_on)}, from made-up sample data. Scripts checked the PDFs, and an AI model judged them and a written record of what a screen reader said. The record may be from an earlier version of the software. No person has checked these PDFs or the AI model&apos;s answers. Files that someone uploads are not covered.</p>
      <p>Kinds of PDF tested: {pdf.kinds.join('; ')}.</p>
      <div className="table-scroll" role="region" tabIndex={0} aria-labelledby="pdf-accessibility-results">
        <DataTable aria-labelledby="pdf-accessibility-results">
          <thead>
            <tr>
              <th scope="col">Criterion</th>
              <th scope="col">Level</th>
              <th scope="col">Result</th>
              <th scope="col">Notes</th>
            </tr>
          </thead>
          <tbody>
            {pdf.criteria.map((c) => (
              <tr key={c.id}>
                <td>{c.id} {c.title}{c.new_in_2_2 && ' (new in WCAG 2.2)'}</td>
                <td>{c.level}</td>
                <td><Badge result={c.result} /></td>
                <td>{c.note}</td>
              </tr>
            ))}
          </tbody>
        </DataTable>
      </div>
    </>
  );
}

/** Every WCAG criterion, and how DocketHall did on it in its own tests. */
export default function AccessibilityResults() {
  const [results, setResults] = useState<Results | null>(null);
  const [error, setError] = useState('');
  const [tries, setTries] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    setError('');
    publicFetch('/api/pages/public/accessibility-results', { signal: ctrl.signal })
      .then((found) => { if (!ctrl.signal.aborted) setResults(found); })
      .catch((err) => { if (!ctrl.signal.aborted) setError(err.message); });
    return () => ctrl.abort();
  }, [tries]);

  return (
    <div className="divided">
      <h3 id="accessibility-results">Test Results for Each WCAG Criterion</h3>
      {error && <LoadError message={`The test results could not be loaded: ${error}`} onRetry={() => setTries((n) => n + 1)} />}
      {!error && !results && <LoadingSkeleton variant="table" label="Loading test results…" />}
      {!error && results && (
        <div className="table-scroll" role="region" tabIndex={0} aria-labelledby="accessibility-results">
          <DataTable aria-labelledby="accessibility-results">
            <thead>
              <tr>
                <th scope="col">Criterion</th>
                <th scope="col">Level</th>
                <th scope="col">Result</th>
                <th scope="col">How It Was Tested</th>
              </tr>
            </thead>
            <tbody>
              {results.criteria.map((c) => (
                <tr key={c.id}>
                  <td>{c.id} {c.title}{c.new_in_2_2 && ' (new in WCAG 2.2)'}</td>
                  <td>{c.level}</td>
                  <td><Badge result={c.result} /></td>
                  <td>
                    {c.tested.length > 0 && `${sentence(c.tested.join(', '))}, on ${counted(c.places, 'page or task', 'pages and tasks')}. `}
                    {c.note}
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      )}
      {!error && results?.pdf && <PdfResults pdf={results.pdf} />}
    </div>
  );
}
