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

import { useId } from 'react';
import { formatDate } from '../../core/api.js';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import { useApi } from '../../core/useApi.js';
import type { AcceptedAgreementOut } from '../../core/apiTypes/index.js';
import type { Reservation } from './types.js';

/** The rental agreement as this renter accepted it. The facility may have other words by now. */
export default function AgreementDialog({ reservation, onClose }: { reservation: Reservation; onClose: () => void }) {
  const titleId = useId();
  const { data, error } = useApi<AcceptedAgreementOut>(`/api/calendar/reservations/${reservation.id}/agreement`);
  return (
    <ModalDialog ariaLabelledBy={titleId} onClose={onClose} className="modal-backdrop">
      <div className="modal-card">
        <ModalHeader id={titleId}>Rental Agreement — {reservation.reservation_number}</ModalHeader>
        {error && <p className="error-msg" role="alert">{error}</p>}
        {!data && !error && <LoadingSkeleton label="Loading the agreement…" />}
        {data && (
          <>
            <p>{data.requester_name} accepted this text on {formatDate(data.agreed_at)}.</p>
            <div className="agreement-text" role="region" aria-label="Accepted agreement" tabIndex={0}>{data.agreement}</div>
          </>
        )}
        <div className="actions actions-end"><CloseDialogButton>Close</CloseDialogButton></div>
      </div>
    </ModalDialog>
  );
}
