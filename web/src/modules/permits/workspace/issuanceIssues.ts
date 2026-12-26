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


import { formatMoney } from '../../../core/api.js';
import { hasPayableFee } from '../../../core/money.js';
import type { ContractorCheck, PermitDetail } from '../detailTypes.js';

interface Decision {
  permit: PermitDetail;
  fee: string;
  feeChanged: boolean;
  payStatus: string;
  amountDue?: string | null;
}

function feeIssues({ permit, fee, feeChanged, payStatus, amountDue }: Decision) {
  const issues: string[] = [];
  const unpaidFee = feeChanged ? (hasPayableFee(fee) ? fee : '') : amountDue;
  if (payStatus === 'unpaid' && unpaidFee) {
    issues.push(`Assessed fee (${unpaidFee}) is still unpaid`);
  }
  const escrowDue = Number(permit.fee_summary?.escrow_due_cents || 0);
  if (escrowDue > 0) {
    issues.push(`Escrow deposit of ${formatMoney(escrowDue / 100)} has not been received`);
  }
  return issues;
}

/**
 * Whether the server holds back issuing, so that overriding it needs a reason. An unpaid fee and unfinished
 * steps only warn on this screen.
 */
export function overrideNeedsReason(permit: PermitDetail, status: string, contractorCheck?: ContractorCheck | null) {
  const documentsMissing = (permit.missing_documents || []).length > 0;
  if (status === 'approved') return documentsMissing;
  return documentsMissing
    || (permit.unmet_prerequisites || []).length > 0
    || Number(permit.fee_summary?.escrow_due_cents || 0) > 0
    || Boolean(contractorCheck?.matched && !contractorCheck.compliant);
}

/** What a certificate does not wait for, but staff should know before they give one out. */
export function openAtCertificate(permit: PermitDetail) {
  const missing = permit.missing_documents || [];
  const balance = Number(permit.fee_summary?.balance_due_cents || 0);
  return [
    ...(missing.length > 0 ? [`Missing documents: ${missing.join(', ')}.`] : []),
    ...(balance > 0 ? [`Unpaid balance: ${formatMoney(balance / 100)}.`] : []),
  ].join(' ');
}

/** What still stands between this permit and being approved or issued. */
export function issuanceIssuesFor({ permit, status, fee, feeChanged, payStatus, amountDue, contractorCheck }: Decision & {
  status: string; contractorCheck?: ContractorCheck | null;
}) {
  if (!['approved', 'issued'].includes(status) || permit.status === status) return [];
  const issues: string[] = [];
  if ((permit.missing_documents || []).length > 0) {
    issues.push(`Required documents are missing: ${permit.missing_documents.join(', ')}`);
  }
  // Only documents hold approval.
  if (status === 'approved') return issues;
  if ((permit.unmet_prerequisites || []).length > 0) {
    issues.push(`Unmet prerequisite permit(s): ${permit.unmet_prerequisites.map((p) => p.permit_number).join(', ')}`);
  }
  if (contractorCheck?.matched && !contractorCheck.compliant) {
    issues.push(`Contractor compliance blocked: ${(contractorCheck.issues || []).join('; ')}`);
  }
  issues.push(...feeIssues({ permit, fee, feeChanged, payStatus, amountDue }));
  const openSteps = (permit.workflow_steps || []).filter((w) => ['pending', 'in_progress', 'revisions_required'].includes(w.status));
  if (openSteps.length > 0) {
    issues.push(`${openSteps.length} workflow step(s) not yet approved`);
  }
  return issues;
}
