import React, { useId } from 'react';
import type { ChangeEvent, InputHTMLAttributes } from 'react';
import type { CustomQuestion } from './componentTypes.js';
import Field from './Field.jsx';
import { ImperviousTableQuestion, RadioQuestion, YesNoExplainQuestion } from './CustomQuestionGroups.jsx';

export { computeImperviousChange } from './CustomQuestionGroups.jsx';

/** Questions about the person filling in the form. The server's limits are in api/app/contact_answers.py. */
const CONTACT_INPUTS: Record<string, InputHTMLAttributes<HTMLInputElement>> = {
  name: { type: 'text', autoComplete: 'name', maxLength: 160 },
  email: { type: 'email', autoComplete: 'email', maxLength: 254 },
  phone: { type: 'tel', autoComplete: 'tel', maxLength: 60 },
  address: { type: 'text', autoComplete: 'street-address', maxLength: 300 },
};

/** The first question of each contact kind: { name: 'your_name', phone: 'cell' }. */
function contactKeys(fields?: CustomQuestion[] | null) {
  const keys: Record<string, string> = {};
  for (const f of fields || []) {
    if (Object.hasOwn(CONTACT_INPUTS, f.type!) && !keys[f.type!]) keys[f.type!] = f.key; // a missing type matches no kind
  }
  return keys;
}

/** Answers to start a form with, from `loadKnownContact()`. */
export function answersFromContact(fields: CustomQuestion[] | null | undefined, contact: object) {
  const known = contact as Record<string, unknown>; // read by kind: name, email, phone, address
  return Object.fromEntries(
    Object.entries(contactKeys(fields)).filter(([kind]) => known[kind]).map(([kind, key]) => [key, known[kind]]),
  );
}

/** The contact details among the answers, for `saveKnownContact()`. */
export function contactFromAnswers(fields: CustomQuestion[] | null | undefined, answers: Record<string, unknown>) {
  return Object.fromEntries(Object.entries(contactKeys(fields)).map(([kind, key]) => [kind, answers[key]]));
}

/** One custom question, drawn for its type. */
interface CustomFieldProps {
  field: CustomQuestion;
  fields: CustomQuestion[];
  data: Record<string, unknown>;
  uid: string;
  readOnly: boolean;
  updateField: (key: string, value: unknown) => void;
}

function CustomField({ field: f, fields, data, uid, readOnly, updateField }: CustomFieldProps) {
  const key = f.key;
  const ftype = f.type || 'text';
  const fval = data[key];
  const helpId = f.help_text ? `${uid}-cf-${key}-help` : undefined;
  const needed = Boolean(f.required) && !readOnly;
  const group = { field: f, value: fval, helpId, needed, readOnly, updateField };

  if (ftype === 'yes_no_explain') return <YesNoExplainQuestion {...group} />;
  if (ftype === 'radio') return <RadioQuestion {...group} />;
  if (ftype === 'impervious_table') return <ImperviousTableQuestion {...group} />;

  const field = { required: needed, hint: f.help_text };
  const text = fval !== undefined && fval !== null ? String(fval) : '';
  const change = (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => updateField(key, e.target.value);

  if (ftype === 'select') {
    return (
      <Field label={f.label} {...field}>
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
      <Field label={f.label} {...field}>
        <textarea data-field={key} rows={3} readOnly={readOnly} value={typeof fval === 'string' ? fval : ''} onChange={change} />
      </Field>
    );
  }

  if (ftype === 'date') {
    const first = fields.find((other) => other.key === f.not_before);
    const rule = first && `Not before “${first.label}”.`;
    return (
      <Field label={f.label} {...field} hint={[f.help_text, rule].filter(Boolean).join(' ')}>
        <input data-field={key} type="date" min={(first && (data[first.key] as string | undefined)) || undefined /* a date answer is text */} readOnly={readOnly} value={text} onChange={change} />
      </Field>
    );
  }

  return (
    <Field label={f.label} {...field}>
      <input
        data-field={key}
        readOnly={readOnly}
        value={text}
        onChange={change}
        {...(CONTACT_INPUTS[ftype] || { type: ftype === 'number' ? 'number' : 'text' })}
      />
    </Field>
  );
}

interface CustomFieldsRendererProps {
  fields?: CustomQuestion[] | null;
  value?: Record<string, unknown> | null;
  onChange?: (answers: Record<string, unknown>) => void;
  readOnly?: boolean;
}

export default function CustomFieldsRenderer({
  fields = [],
  value = {},
  onChange,
  readOnly = false,
}: CustomFieldsRendererProps) {
  const uid = useId();
  if (!Array.isArray(fields) || fields.length === 0) return null;

  const data = value && typeof value === 'object' ? value : {};

  // Group fields by section while preserving field order
  const sections: { title: string; items: CustomQuestion[] }[] = [];
  const sectionMap = new Map<string, { title: string; items: CustomQuestion[] }>();
  for (const f of fields) {
    const sec = (f.section || 'Form Details').trim();
    if (!sectionMap.has(sec)) {
      const bucket = { title: sec, items: [] };
      sectionMap.set(sec, bucket);
      sections.push(bucket);
    }
    sectionMap.get(sec)!.items.push(f); // set above
  }

  function updateField(key: string, nextVal: unknown) {
    if (readOnly || !onChange) return;
    onChange({ ...data, [key]: nextVal });
  }

  return (
    <div className="stack-lg">
      {sections.map((sec, secIdx) => (
        <div key={sec.title} className="form-section" role="group" aria-labelledby={`${uid}-section-${secIdx}`}>
          <h3 id={`${uid}-section-${secIdx}`} className="block-title">{sec.title}</h3>
          {sec.items.map((f) => (
            <CustomField
              key={f.key}
              field={f}
              fields={fields}
              data={data}
              uid={uid}
              readOnly={readOnly}
              updateField={updateField}
            />
          ))}
        </div>
      ))}
    </div>
  );
}
