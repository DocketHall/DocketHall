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

import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { saveKnownContact } from '../../../core/contactPrefill.js';
import { errorFields } from '../../../core/FormError.jsx';
import { missingDocuments } from './missingDocuments.js';
import { saveApplication } from './saveApplication.js';
import { unfinished } from './useAnswerCheck.js';
import type { PermitUse, ShowToast } from '../detailTypes.js';
import type { ApplicationForm } from './useApplicationFields.js';

function confirmWithout(missing: string[]) {
  return confirmAction({
    message: `This application is missing: ${missing.join(', ')}. The city cannot finish its review without ${missing.length === 1 ? 'it' : 'them'}. You can submit now and add documents later.`,
    confirmLabel: 'Submit Without Documents',
  });
}

export function useSaveApplication({ form, selectedUse, forSomeoneElse, showToast, onNavigate }: {
  form: ApplicationForm; selectedUse?: PermitUse | null; forSomeoneElse: boolean; showToast: ShowToast;
  onNavigate: (hash: string) => void;
}) {
  return async (asDraft: boolean) => {
    const {
      draftDocs, queuedDocs, performedBy, contractorCheck, submittedPermit, submitting,
      applicantName, applicantEmail, applicantPhone, setErr, setSubmitting, setChecking,
    } = form;
    if (submitting) return;
    const unchosen = unfinished(form, false);
    if (unchosen) {
      setErr(unchosen);
      return;
    }
    const missing = missingDocuments(
      selectedUse,
      [...draftDocs.map((d) => d.category), ...queuedDocs.map((q) => q.category)],
      performedBy === 'contractor' && contractorCheck?.contractor?.coi_on_file,
      [...draftDocs, ...queuedDocs].map((d) => d.item),
    );
    if (!asDraft && !submittedPermit && missing.length > 0 && !(await confirmWithout(missing))) return;
    setErr(null);
    setSubmitting(true);
    if (!forSomeoneElse) saveKnownContact({ name: applicantName, email: applicantEmail, phone: applicantPhone });
    try {
      const { saved, message } = await saveApplication(form, asDraft);
      showToast(message, 'ok');
      onNavigate(forSomeoneElse && !asDraft ? `#permits-review/${saved.id}` : '#my-permits');
    } catch (error) {
      setErr(error);
      // A field to correct is on the form; anything else can be tried again from here.
      if (errorFields(error).length) setChecking(false);
    } finally {
      setSubmitting(false);
    }
  };
}
