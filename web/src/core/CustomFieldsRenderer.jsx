import React, { useId } from 'react';

export function computeImperviousChange(existingVal, proposedVal) {
  const e = parseFloat(String(existingVal || '').replace(/,/g, ''));
  const p = parseFloat(String(proposedVal || '').replace(/,/g, ''));
  if (!Number.isFinite(e) || !Number.isFinite(p)) return '';
  const diff = p - e;
  return Number.isInteger(diff) ? String(diff) : diff.toFixed(1);
}

// Single fields are announced as required by the control itself; a group or table is not.
function RequiredMark({ spoken = false }) {
  return (
    <>
      <span aria-hidden="true" className="u-text-red-600 u-ml-4px">*</span>
      {spoken && <span className="sr-only"> (required)</span>}
    </>
  );
}

export default function CustomFieldsRenderer({
  fields = [],
  value = {},
  onChange,
  readOnly = false,
}) {
  const uid = useId();
  if (!Array.isArray(fields) || fields.length === 0) return null;

  const data = value && typeof value === 'object' ? value : {};

  // Group fields by section while preserving field order
  const sections = [];
  const sectionMap = new Map();
  for (const f of fields) {
    const sec = (f.section || 'Form Details').trim();
    if (!sectionMap.has(sec)) {
      const bucket = { title: sec, items: [] };
      sectionMap.set(sec, bucket);
      sections.push(bucket);
    }
    sectionMap.get(sec).items.push(f);
  }

  function updateField(key, nextVal) {
    if (readOnly || !onChange) return;
    onChange({ ...data, [key]: nextVal });
  }

  return (
    <div className="u-display-flex u-dir-column u-gap-100">
      {sections.map((sec) => (
        <div
          key={sec.title}
          className="u-border-1px-solid-slate-200 u-radius-8px u-bg-slate-50 u-p-85 u-display-flex u-dir-column u-gap-75"
        >
          <h3 className="u-m-0 u-fs-78 u-fw-700 u-text-transform-uppercase u-tracking-p04em u-text-slate-600 u-border-bottom-1px-solid-slate-200 u-pb-35">
            {sec.title}
          </h3>
          {sec.items.map((f) => {
            const key = f.key;
            const ftype = f.type || 'text';
            const fval = data[key];
            const helpId = f.help_text ? `${uid}-cf-${key}-help` : undefined;
            const needed = Boolean(f.required) && !readOnly;

            if (ftype === 'yes_no_explain') {
              const obj = fval && typeof fval === 'object' ? fval : { answer: '', explanation: '' };
              const answer = obj.answer || '';
              const explanation = obj.explanation || '';
              return (
                <fieldset key={key} aria-describedby={helpId} className="u-bg-white u-border-1px-solid-slate-200 u-radius-6px u-p-65 u-m-0 u-display-flex u-dir-column u-gap-45">
                  <legend className="u-fs-90 u-fw-600 u-p-0-p25rem">
                    {f.label}
                    {f.required && <RequiredMark spoken />}
                  </legend>
                  {f.help_text && <div id={helpId} className="muted u-fs-80">{f.help_text}</div>}
                  <div className="u-display-flex u-gap-75 u-items-center">
                    {['yes', 'no'].map((opt, optIdx) => (
                      <label key={opt} style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.86rem', cursor: readOnly ? 'default' : 'pointer' }}>
                        <input
                          type="radio"
                          className="u-w-auto u-shrink-0"
                          name={`cf-${key}`}
                          value={opt}
                          data-field={optIdx === 0 ? key : undefined}
                          required={needed}
                          disabled={readOnly}
                          checked={answer === opt}
                          onChange={() => updateField(key, { ...obj, answer: opt })}
                        />
                        <span>{opt === 'yes' ? 'Yes' : 'No'}</span>
                      </label>
                    ))}
                  </div>
                  <textarea
                    rows={2}
                    readOnly={readOnly}
                    aria-label={`${f.label} explanation`}
                    aria-describedby={helpId}
                    required={needed}
                    value={explanation}
                    onChange={(e) => updateField(key, { ...obj, explanation: e.target.value })}
                    placeholder="Why or why not? Provide details..."
                  />
                </fieldset>
              );
            }

            if (ftype === 'radio') {
              const opts = Array.isArray(f.options) ? f.options : [];
              return (
                <fieldset key={key} aria-describedby={helpId} className="u-bg-white u-border-1px-solid-slate-200 u-radius-6px u-p-65 u-m-0 u-display-flex u-dir-column u-gap-40">
                  <legend className="u-fs-90 u-fw-600 u-p-0-p25rem">
                    {f.label}
                    {f.required && <RequiredMark spoken />}
                  </legend>
                  {f.help_text && <div id={helpId} className="muted u-fs-80">{f.help_text}</div>}
                  <div className="u-display-flex u-dir-column u-gap-35 u-mt-20">
                    {opts.map((opt, optIdx) => (
                      <label key={opt} style={{ display: 'flex', alignItems: 'center', gap: '.45rem', fontSize: '.9rem', cursor: readOnly ? 'default' : 'pointer' }}>
                        <input
                          type="radio"
                          className="u-w-auto u-shrink-0"
                          name={`cf-${key}`}
                          value={opt}
                          data-field={optIdx === 0 ? key : undefined}
                          required={needed}
                          disabled={readOnly}
                          checked={fval === opt}
                          onChange={() => updateField(key, opt)}
                        />
                        <span>{opt}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>
              );
            }

            if (ftype === 'select') {
              const opts = Array.isArray(f.options) ? f.options : [];
              return (
                <div key={key} className="field">
                  <label htmlFor={`${uid}-cf-${key}`}>
                    {f.label}
                    {f.required && <RequiredMark />}
                  </label>
                  {f.help_text && <div id={helpId} className="muted u-fs-80 u-mb-3px">{f.help_text}</div>}
                  <select
                    id={`${uid}-cf-${key}`}
                    data-field={key}
                    aria-describedby={helpId}
                    required={Boolean(f.required) && !readOnly}
                    aria-required={f.required ? 'true' : undefined}
                    disabled={readOnly}
                    value={typeof fval === 'string' ? fval : ''}
                    onChange={(e) => updateField(key, e.target.value)}
                  >
                    <option value="">Select an option…</option>
                    {opts.map((opt) => (
                      <option key={opt} value={opt}>{opt}</option>
                    ))}
                  </select>
                </div>
              );
            }

            if (ftype === 'impervious_table') {
              const rowLabels = Array.isArray(f.rows) && f.rows.length > 0
                ? f.rows
                : [
                    'Home Footprint',
                    'Garage',
                    'Deck / Porch / Patio',
                    'Driveway / Parking',
                    'Total Impervious Surface (sq ft)',
                  ];
              const tableVal = fval && typeof fval === 'object' ? fval : {};
              const updateCell = (rowName, col, cellVal) => {
                const prevRow = tableVal[rowName] && typeof tableVal[rowName] === 'object' ? tableVal[rowName] : {};
                const nextRow = { ...prevRow, [col]: cellVal };
                if (col === 'existing' || col === 'proposed') {
                  // A total that can no longer be worked out is cleared; one typed by hand stays.
                  const auto = computeImperviousChange(nextRow.existing, nextRow.proposed);
                  const wasAuto = computeImperviousChange(prevRow.existing, prevRow.proposed) === String(prevRow.change ?? '');
                  if (auto !== '' || wasAuto) nextRow.change = auto;
                }
                updateField(key, { ...tableVal, [rowName]: nextRow });
              };

              return (
                <div key={key} className="u-bg-white u-border-1px-solid-slate-200 u-radius-6px u-p-65">
                  <div className="u-fs-90 u-fw-600 u-mb-25">
                    {f.label}
                    {f.required && <RequiredMark spoken />}
                  </div>
                  {f.help_text && <div id={helpId} className="muted u-fs-80 u-mb-40">{f.help_text}</div>}
                  <div role="region" aria-label={f.label || 'Custom field table'} tabIndex={0} className="u-scroll-x">
                    <table aria-label={f.label || 'Custom field table'} aria-describedby={helpId} className="u-fs-82">
                      <thead>
                        <tr>
                          <th scope="col">Surface</th>
                          <th scope="col">Existing (sq ft)</th>
                          <th scope="col">Proposed (sq ft)</th>
                          <th scope="col">Change (sq ft)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rowLabels.map((rname, rowIdx) => {
                          const rv = tableVal[rname] && typeof tableVal[rname] === 'object' ? tableVal[rname] : {};
                          return (
                            <tr key={rname}>
                              <th scope="row" className="u-text-align-left">{rname}</th>
                              {['existing', 'proposed', 'change'].map((col) => (
                                <td key={col}>
                                  <input
                                    type="text"
                                    data-field={rowIdx === 0 && col === 'existing' ? key : undefined}
                                    readOnly={readOnly}
                                    aria-label={`${rname} ${col} (sq ft)`}
                                    value={rv[col] || ''}
                                    onChange={(e) => updateCell(rname, col, e.target.value)}
                                    placeholder="—"
                                    className="u-fs-80 u-p-3px-6px"
                                  />
                                </td>
                              ))}
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              );
            }

            if (ftype === 'textarea') {
              return (
                <div key={key} className="field">
                  <label htmlFor={`${uid}-cf-${key}`}>
                    {f.label}
                    {f.required && <RequiredMark />}
                  </label>
                  {f.help_text && <div id={helpId} className="muted u-fs-80 u-mb-3px">{f.help_text}</div>}
                  <textarea
                    id={`${uid}-cf-${key}`}
                    data-field={key}
                    aria-describedby={helpId}
                    required={Boolean(f.required) && !readOnly}
                    aria-required={f.required ? 'true' : undefined}
                    rows={3}
                    readOnly={readOnly}
                    value={typeof fval === 'string' ? fval : ''}
                    onChange={(e) => updateField(key, e.target.value)}
                  />
                </div>
              );
            }

            return (
              <div key={key} className="field">
                <label htmlFor={`${uid}-cf-${key}`}>
                  {f.label}
                  {f.required && <RequiredMark />}
                </label>
                {f.help_text && <div id={helpId} className="muted u-fs-80 u-mb-3px">{f.help_text}</div>}
                <input
                  id={`${uid}-cf-${key}`}
                  data-field={key}
                  aria-describedby={helpId}
                  required={Boolean(f.required) && !readOnly}
                  aria-required={f.required ? 'true' : undefined}
                  type={ftype === 'number' ? 'number' : ftype === 'date' ? 'date' : 'text'}
                  readOnly={readOnly}
                  value={fval !== undefined && fval !== null ? String(fval) : ''}
                  onChange={(e) => updateField(key, e.target.value)}
                />
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}
