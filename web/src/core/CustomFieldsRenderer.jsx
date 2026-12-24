import React, { useId } from 'react';
import Field from './Field.jsx';

export function computeImperviousChange(existingVal, proposedVal) {
  const e = parseFloat(String(existingVal || '').replace(/,/g, ''));
  const p = parseFloat(String(proposedVal || '').replace(/,/g, ''));
  if (!Number.isFinite(e) || !Number.isFinite(p)) return '';
  const diff = p - e;
  return Number.isInteger(diff) ? String(diff) : diff.toFixed(1);
}

/** Questions about the person filling in the form. The server's limits are in api/app/contact_answers.py. */
const CONTACT_INPUTS = {
  name: { type: 'text', autoComplete: 'name', maxLength: 160 },
  email: { type: 'email', autoComplete: 'email', maxLength: 254 },
  phone: { type: 'tel', autoComplete: 'tel', maxLength: 60 },
  address: { type: 'text', autoComplete: 'street-address', maxLength: 300 },
};

/** The first question of each contact kind: { name: 'your_name', phone: 'cell' }. */
function contactKeys(fields) {
  const keys = {};
  for (const f of fields || []) {
    if (Object.hasOwn(CONTACT_INPUTS, f.type) && !keys[f.type]) keys[f.type] = f.key;
  }
  return keys;
}

/** Answers to start a form with, from `loadKnownContact()`. */
export function answersFromContact(fields, contact) {
  return Object.fromEntries(
    Object.entries(contactKeys(fields)).filter(([kind]) => contact[kind]).map(([kind, key]) => [key, contact[kind]]),
  );
}

/** The contact details among the answers, for `saveKnownContact()`. */
export function contactFromAnswers(fields, answers) {
  return Object.fromEntries(Object.entries(contactKeys(fields)).map(([kind, key]) => [kind, answers[key]]));
}

/** Several controls under one question. A single control is a `Field`. */
function Question({ field, helpId, children }) {
  return (
    <fieldset className="custom-question" aria-describedby={helpId}>
      <legend>
        {field.label}
        {field.required && <span className="required-mark"> (required)</span>}
      </legend>
      {field.help_text && <p id={helpId} className="field-hint">{field.help_text}</p>}
      {children}
    </fieldset>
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
    <div className="custom-fields">
      {sections.map((sec, secIdx) => (
        <div key={sec.title} className="form-section" role="group" aria-labelledby={`${uid}-section-${secIdx}`}>
          <h3 id={`${uid}-section-${secIdx}`} className="form-section-title">{sec.title}</h3>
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
                <Question key={key} field={f} helpId={helpId}>
                  <div className="custom-question-choices inline">
                    {['yes', 'no'].map((opt, optIdx) => (
                      <label key={opt} className="check">
                        <input
                          type="radio"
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
                </Question>
              );
            }

            if (ftype === 'radio') {
              const opts = Array.isArray(f.options) ? f.options : [];
              return (
                <Question key={key} field={f} helpId={helpId}>
                  <div className="custom-question-choices">
                    {opts.map((opt, optIdx) => (
                      <label key={opt} className="check">
                        <input
                          type="radio"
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
                </Question>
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
                <Question key={key} field={f} helpId={helpId}>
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
                </Question>
              );
            }

            const field = { required: needed, hint: f.help_text };
            const text = fval !== undefined && fval !== null ? String(fval) : '';
            const change = (e) => updateField(key, e.target.value);

            if (ftype === 'select') {
              return (
                <Field label={f.label} key={key} {...field}>
                  <select data-field={key} disabled={readOnly} value={typeof fval === 'string' ? fval : ''} onChange={change}>
                    <option value="">Select an option…</option>
                    {(Array.isArray(f.options) ? f.options : []).map((opt) => (
                      <option key={opt} value={opt}>{opt}</option>
                    ))}
                  </select>
                </Field>
              );
            }

            if (ftype === 'textarea') {
              return (
                <Field label={f.label} key={key} {...field}>
                  <textarea data-field={key} rows={3} readOnly={readOnly} value={typeof fval === 'string' ? fval : ''} onChange={change} />
                </Field>
              );
            }

            if (ftype === 'date') {
              const first = fields.find((other) => other.key === f.not_before);
              const rule = first && `Not before “${first.label}”.`;
              return (
                <Field label={f.label} key={key} {...field} hint={[f.help_text, rule].filter(Boolean).join(' ')}>
                  <input data-field={key} type="date" min={(first && data[first.key]) || undefined} readOnly={readOnly} value={text} onChange={change} />
                </Field>
              );
            }

            return (
              <Field label={f.label} key={key} {...field}>
                <input
                  data-field={key}
                  readOnly={readOnly}
                  value={text}
                  onChange={change}
                  {...(CONTACT_INPUTS[ftype] || { type: ftype === 'number' ? 'number' : 'text' })}
                />
              </Field>
            );
          })}
        </div>
      ))}
    </div>
  );
}
