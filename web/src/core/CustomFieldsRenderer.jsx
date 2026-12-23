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
      <span aria-hidden="true" style={{ color: 'var(--cd-red-600)', marginLeft: 4 }}>*</span>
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
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      {sections.map((sec) => (
        <div
          key={sec.title}
          style={{
            border: '1px solid var(--cd-slate-200)',
            borderRadius: 8,
            background: 'var(--cd-slate-50)',
            padding: '.85rem',
            display: 'flex',
            flexDirection: 'column',
            gap: '.75rem',
          }}
        >
          <h3 style={{ margin: 0, fontSize: '.78rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.04em', color: 'var(--cd-slate-600)', borderBottom: '1px solid var(--cd-slate-200)', paddingBottom: '.35rem' }}>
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
                <fieldset key={key} aria-describedby={helpId} style={{ background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, padding: '.65rem', margin: 0, display: 'flex', flexDirection: 'column', gap: '.45rem' }}>
                  <legend style={{ fontSize: '.9rem', fontWeight: 600, padding: '0 .25rem' }}>
                    {f.label}
                    {f.required && <RequiredMark spoken />}
                  </legend>
                  {f.help_text && <div id={helpId} className="muted" style={{ fontSize: '.8rem' }}>{f.help_text}</div>}
                  <div style={{ display: 'flex', gap: '.75rem', alignItems: 'center' }}>
                    {['yes', 'no'].map((opt, optIdx) => (
                      <label key={opt} style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.86rem', cursor: readOnly ? 'default' : 'pointer' }}>
                        <input
                          type="radio"
                          style={{ width: 'auto', flexShrink: 0 }}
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
                <fieldset key={key} aria-describedby={helpId} style={{ background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, padding: '.65rem', margin: 0, display: 'flex', flexDirection: 'column', gap: '.4rem' }}>
                  <legend style={{ fontSize: '.9rem', fontWeight: 600, padding: '0 .25rem' }}>
                    {f.label}
                    {f.required && <RequiredMark spoken />}
                  </legend>
                  {f.help_text && <div id={helpId} className="muted" style={{ fontSize: '.8rem' }}>{f.help_text}</div>}
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '.35rem', marginTop: '.2rem' }}>
                    {opts.map((opt, optIdx) => (
                      <label key={opt} style={{ display: 'flex', alignItems: 'center', gap: '.45rem', fontSize: '.9rem', cursor: readOnly ? 'default' : 'pointer' }}>
                        <input
                          type="radio"
                          style={{ width: 'auto', flexShrink: 0 }}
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
                  {f.help_text && <div id={helpId} className="muted" style={{ fontSize: '.8rem', marginBottom: 3 }}>{f.help_text}</div>}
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
                <div key={key} style={{ background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, padding: '.65rem' }}>
                  <div style={{ fontSize: '.9rem', fontWeight: 600, marginBottom: '.25rem' }}>
                    {f.label}
                    {f.required && <RequiredMark spoken />}
                  </div>
                  {f.help_text && <div id={helpId} className="muted" style={{ fontSize: '.8rem', marginBottom: '.4rem' }}>{f.help_text}</div>}
                  <div role="region" aria-label={f.label || 'Custom field table'} tabIndex={0} style={{ overflowX: 'auto' }}>
                    <table aria-label={f.label || 'Custom field table'} aria-describedby={helpId} style={{ fontSize: '.82rem' }}>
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
                              <th scope="row" style={{ textAlign: 'left' }}>{rname}</th>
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
                                    style={{ fontSize: '.8rem', padding: '3px 6px' }}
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
                  {f.help_text && <div id={helpId} className="muted" style={{ fontSize: '.8rem', marginBottom: 3 }}>{f.help_text}</div>}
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
                {f.help_text && <div id={helpId} className="muted" style={{ fontSize: '.8rem', marginBottom: 3 }}>{f.help_text}</div>}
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
