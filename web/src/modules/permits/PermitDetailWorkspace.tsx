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


import { useCallback, useState } from 'react';
import LoadError from '../../core/LoadError.jsx';
import { useFeature } from '../../core/features.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { amountDue as amountDueOn } from './permitFees.js';
import ApplicantChangesPanel from './ApplicantChangesPanel.jsx';
import PermitNextStep from './PermitNextStep.jsx';
import { hasPlanning } from './decisionDeadline.js';
import { outstandingReviewTags } from './tabs/PermitWorkflowTab.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import ApplicantStatus from './workspace/ApplicantStatus.jsx';
import AsBuiltCard from './workspace/AsBuiltCard.jsx';
import CloseoutNotice from './workspace/CloseoutNotice.jsx';
import FeeStrip from './workspace/FeeStrip.jsx';
import OverviewTab from './workspace/OverviewTab.jsx';
import PermitAlerts from './workspace/PermitAlerts.jsx';
import PermitSummary from './workspace/PermitSummary.jsx';
import PermitTabList from './workspace/PermitTabList.jsx';
import PermitTabPanel from './workspace/PermitTabPanel.jsx';
import SendForReviewForm from './workspace/SendForReviewForm.jsx';
import WorkspaceHeader from './workspace/WorkspaceHeader.jsx';
import { usePermitCheckout } from './workspace/usePermitCheckout.js';
import { usePermitLookups } from './workspace/usePermitLookups.js';
import { usePaymentAsked } from './workspace/usePaymentAsked.js';
import { useTab } from '../../core/address.js';
import type { Me, PermitDetail } from './detailTypes.js';

interface PermitDetailWorkspaceProps {
  permit: PermitDetail;
  me: Me | null | undefined;
  isManager?: boolean;
  inspectionsEnabled?: boolean;
  onUpdated: (permit: PermitDetail) => void;
  onDeleted?: (permit: PermitDetail) => void;
  onBack: () => void;
}

const PERMIT_TABS = ['overview', 'planning', 'fees', 'workflow', 'approvals', 'inspections', 'documents'];

export default function PermitDetailWorkspace({ permit, me, isManager = false, inspectionsEnabled = true, onUpdated: keepPermit, onDeleted, onBack }: PermitDetailWorkspaceProps) {
  const permitId = permit.id;
  // A save answers with the whole permit. What the server works out from it is asked for again.
  const onUpdated = useCallback((updated: PermitDetail) => {
    keepPermit(updated);
    void refresh(`/api/permits/${permitId}/next`, `/api/ai/permits/${permitId}/reviews`);
  }, [keepPermit, permitId]);
  // Each tab has its own address under the permit's. What is typed in the forms is kept between tabs.
  const section = `${isManager ? 'permits-review' : 'my-permits'}/${permit.id}`;
  const within = `/app/${section}`;
  const [sendReviewOpen, setSendReviewOpen] = useState(false);
  const [picked, setTab] = useTab(section, PERMIT_TABS);
  const planningShown = isManager || hasPlanning(permit);
  const approvalsShown = isManager || [permit.agency_approvals, permit.conditions, permit.as_built_criteria].some((list) => (list || []).length > 0);
  const shown: Record<string, boolean> = { inspections: inspectionsEnabled, planning: planningShown, approvals: approvalsShown };
  const tab = shown[picked] === false ? 'overview' : picked;
  const headingRef = useViewFocus(permit.id, { focusOnMount: true });
  const keepRef = useKeepFocus();
  const { paymentAsked, askPayment } = usePaymentAsked(tab, setTab);
  usePageTitle(`${permit.permit_number}: ${tab.charAt(0).toUpperCase()}${tab.slice(1)}`);
  const contractorsOn = useFeature('permits', 'contractors');
  const showToast = useToast();
  const {
    staffUsers, registeredContractors, customFieldDefs, linkCandidates, outsideAgencies,
    paymentsEnabled, externalPayUrl, payInstructions, lookupFailures, retryLookups,
  } = usePermitLookups(permit, isManager, contractorsOn);
  const { busy, startPermitCheckout } = usePermitCheckout(permit.id, showToast);

  const outstandingTags = outstandingReviewTags(permit);
  const readyForCloseout = (
    isManager
    && permit.status === 'issued'
    && ['passed', 'costs_unpaid'].includes(permit.certificate_of_occupancy)
  );

  return (
    <div ref={keepRef}>
      <div>
      <WorkspaceHeader
        permit={permit}
        me={me}
        inspectionsEnabled={inspectionsEnabled}
        isManager={isManager}
        outstandingTags={outstandingTags}
        headingRef={headingRef}
        sendReviewOpen={sendReviewOpen}
        setSendReviewOpen={setSendReviewOpen}
        onBack={onBack}
        onUpdated={onUpdated}
        onDeleted={onDeleted}
        showToast={showToast}
      />

      {lookupFailures.length > 0 && (
        <LoadError message={`Could not load ${lookupFailures.join(', ')}. Some choices may be missing.`} onRetry={retryLookups} />
      )}

      <FeeStrip
        permit={permit}
        paymentsEnabled={paymentsEnabled}
        externalPayUrl={externalPayUrl}
        busy={busy}
        startPermitCheckout={startPermitCheckout}
        setTab={setTab}
      />

      {isManager && <PermitNextStep key={permit.id} within={within} permit={permit} username={me?.username} inspectionsEnabled={inspectionsEnabled} onUpdated={onUpdated} onOpenFees={askPayment} onOpenTab={setTab} />}
      {!isManager && permit.status === 'needs_info' && (
        <ApplicantChangesPanel permit={permit} onUpdated={onUpdated} onOpenDocuments={() => setTab('documents')} />
      )}

      {isManager && (
        <SendForReviewForm permit={permit} within={within} staffUsers={staffUsers} open={sendReviewOpen} onClose={() => setSendReviewOpen(false)} onUpdated={onUpdated} />
      )}

      </div>

      <PermitAlerts isManager={isManager} permit={permit} tab={tab} setTab={setTab} />

      {readyForCloseout && <CloseoutNotice inspectionsEnabled={inspectionsEnabled} permit={permit} onUpdated={onUpdated} />}

      {permit.as_built_status && permit.as_built_status !== 'not_required' && (
        <AsBuiltCard permit={permit} within={within} me={me} isManager={isManager} onUpdated={onUpdated} />
      )}

      <PermitTabList planningShown={planningShown} approvalsShown={approvalsShown} permit={permit} tab={tab} setTab={setTab} isManager={isManager} inspectionsEnabled={inspectionsEnabled} />

      <div className="permit-apply-layout">
      <div className="shrinkable">
      <PermitTabPanel
        tab={tab}
        permit={permit}
        me={me}
        isManager={isManager}
        inspectionsEnabled={inspectionsEnabled}
        staffUsers={staffUsers}
        outsideAgencies={outsideAgencies}
        paymentAsked={paymentAsked}
        onUpdated={onUpdated}
      >
        <OverviewTab
          permit={permit}
          within={within}
          isManager={isManager}
          inspectionsEnabled={inspectionsEnabled}
          contractorsOn={contractorsOn}
          staffUsers={staffUsers}
          registeredContractors={registeredContractors}
          customFieldDefs={customFieldDefs}
          linkCandidates={linkCandidates}
          outstandingTags={outstandingTags}
          onAddReviewer={() => setSendReviewOpen(true)}
          onUpdated={onUpdated}
          applicantStatus={(
            <ApplicantStatus
              permit={permit}
              paymentsEnabled={paymentsEnabled}
              externalPayUrl={externalPayUrl}
              payInstructions={payInstructions}
              amountDue={amountDueOn(permit)}
              busy={busy}
              startPermitCheckout={startPermitCheckout}
            />
          )}
        />
      </PermitTabPanel>
      </div>

      <PermitSummary permit={permit} inspectionsEnabled={inspectionsEnabled} />
      </div>
    </div>
  );
}
