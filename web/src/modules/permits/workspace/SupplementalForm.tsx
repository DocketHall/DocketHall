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

import { useWatch } from 'react-hook-form';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { openedParts } from '../../../core/openedText.js';
import { useToast } from '../../../core/toast.jsx';
import CustomFieldsRenderer from '../CustomFieldsRenderer.jsx';
import type { CustomData, CustomField, PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** The questions of the permit type, or, when it has none any more, those that were answered. */
const questionsFor = (fields: CustomField[], answers: CustomData): CustomField[] => (fields.length > 0 ? fields : Object.entries(answers).map(([key, answer]) => ({
  key,
  section: '',
  label: key.replace(/_/g, ' '),
  required: false,
  type: typeof answer === 'object' && answer !== null && 'answer' in answer ? 'yes_no_explain' : 'text',
  help_text: '',
})));

function AnswersForm({ permit, within, customFieldDefs, onUpdated }: Answers) {
  const showToast = useToast();
  const form = useAppForm({
    values: permit.custom_data || {},
    record: permit.id,
    within,
    send: (_, { changes, opened }) => api<PermitDetailOut>(`/api/permits/${permit.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ custom_data: changes }),
      opened: openedParts('custom_data', changes, opened),
    }),
    done: (updated) => {
      onUpdated(updated);
      showToast('Application form responses saved', 'ok');
    },
  });
  const answers = useWatch({ control: form.control });
  return (
    // Staff may save part of the answers, so the browser does not insist on the required ones.
    <Form of={form} noValidate className="divided-section">
      <div className="between card-heading">
        <h2>Supplemental Application Form</h2>
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Save Form Responses</BusyButton>
      </div>
      <CustomFieldsRenderer
        fields={questionsFor(customFieldDefs, answers)}
        value={answers}
        onChange={(next) => {
          for (const [key, answer] of Object.entries(next)) if (answer !== answers[key]) form.set(key, answer);
        }}
      />
    </Form>
  );
}

interface Answers {
  permit: PermitDetail; within: string; customFieldDefs: CustomField[]; onUpdated: (permit: PermitDetail) => void;
}

export default function SupplementalForm({ isManager, ...props }: Answers & { isManager?: boolean }) {
  const answers = props.permit.custom_data || {};
  if (!props.customFieldDefs.length && !Object.keys(answers).length) return null;
  if (isManager) return <AnswersForm {...props} />;
  return (
    <div className="divided-section">
      <div className="between card-heading"><h2>Supplemental Application Form</h2></div>
      <CustomFieldsRenderer fields={questionsFor(props.customFieldDefs, answers)} value={answers} readOnly />
    </div>
  );
}
