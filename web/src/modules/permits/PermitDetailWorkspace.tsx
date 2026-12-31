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


import React, { useCallback } from 'react';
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
import { usePermitActions } from './workspace/usePermitActions.js';
import { usePermitData } from './workspace/usePermitData.js';
import { usePermitForms } from './workspace/usePermitForms.js';
import { usePaymentAsked } from './workspace/usePaymentAsked.js';
import { useWorkspaceDrafts } from './workspace/useWorkspaceDrafts.js';
import { useUrlTab } from '../../core/useUrlTab.js';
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

const PERMIT_TABS = ['overview', 'planning', 'fees', 'workflow', 'inspections', 'documents'];

export default function PermitDetailWorkspace({ permit, me, isManager = false, inspectionsEnabled = true, onUpdated: keepPermit, onDeleted, onBack }: PermitDetailWorkspaceProps) {
  const permitId = permit.id;
  // A save answers with the whole permit. What the server works out from it is asked for again.
  const onUpdated = useCallback((updated: PermitDetail) => {
    keepPermit(updated);
    void refresh(`/api/permits/${permitId}/next`, `/api/ai/permits/${permitId}/reviews`);
  }, [keepPermit, permitId]);
  // Each tab has its own address under the permit's. `forms` and `drafts` are kept between tabs.
  const section = `${isManager ? 'permits-review' : 'my-permits'}/${permit.id}`;
  const within = `/app/${section}`;
  const drafts = useWorkspaceDrafts(within);
  const [picked, setTab] = useUrlTab(section, PERMIT_TABS, 'overview');
  const planningShown = isManager || hasPlanning(permit);
  const shown: Record<string, boolean> = { inspections: inspectionsEnabled, planning: planningShown };
  const tab = shown[picked] === false ? 'overview' : picked;
  const headingRef = useViewFocus(permit.id, { focusOnMount: true });
  const keepRef = useKeepFocus();
  const { paymentAsked, askPayment } = usePaymentAsked(tab, setTab);
  usePageTitle(`${permit.permit_number}: ${tab.charAt(0).toUpperCase()}${tab.slice(1)}`);
  const forms = usePermitForms(permit, within);
  const contractorsOn = useFeature('licensing', 'contractors');
  const showToast = useToast();
  const data = usePermitData({ permit, isManager, contractorsOn });
  const actions = usePermitActions({ permit, onUpdated, setAiState: data.setAiState, setAiError: data.setAiError, showToast });
  const { busy, setBusy } = actions;
  const { sendReviewOpen, setSendReviewOpen } = drafts;

  // A draft's fee is payable once the application is submitted.
  const amountDue = amountDueOn(permit);
  const outstandingTags = outstandingReviewTags(permit);
  const readyForCloseout = (
    isManager
    && permit.status === 'issued'
    && permit.certificate_of_occupancy === 'passed'
  );

  return (
    <div ref={keepRef}>
      <div data-unsaved-within={within}>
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

      {data.lookupFailures.length > 0 && (
        <LoadError message={`Could not load ${data.lookupFailures.join(', ')}. Some choices may be missing.`} onRetry={data.retryLookups} />
      )}

      <FeeStrip
        permit={permit}
        paymentsEnabled={data.paymentsEnabled}
        externalPayUrl={data.externalPayUrl}
        busy={busy}
        startPermitCheckout={actions.startPermitCheckout}
        setTab={setTab}
      />

      {isManager && <PermitNextStep key={permit.id} permit={permit} username={me?.username} inspectionsEnabled={inspectionsEnabled} onUpdated={onUpdated} onOpenFees={askPayment} onOpenTab={setTab} />}
      {!isManager && permit.status === 'needs_info' && (
        <ApplicantChangesPanel permit={permit} onUpdated={onUpdated} onOpenDocuments={() => setTab('documents')} />
      )}

      {isManager && sendReviewOpen && (
        <SendForReviewForm {...drafts} permit={permit} staffUsers={data.staffUsers} onUpdated={onUpdated} showToast={showToast} />
      )}

      </div>

      <PermitAlerts isManager={isManager} permit={permit} tab={tab} setTab={setTab} />

      {readyForCloseout && <CloseoutNotice inspectionsEnabled={inspectionsEnabled} permit={permit} busy={busy} setBusy={setBusy} onUpdated={onUpdated} showToast={showToast} />}

      {permit.as_built_status && permit.as_built_status !== 'not_required' && (
        <AsBuiltCard
          permit={permit}
          me={me}
          isManager={isManager}
          busy={busy}
          setBusy={setBusy}
          onUpdated={onUpdated}
          showToast={showToast}
          asBuiltNote={drafts.asBuiltNote}
          setAsBuiltNote={drafts.setAsBuiltNote}
        />
      )}

      <PermitTabList planningShown={planningShown} permit={permit} tab={tab} setTab={setTab} isManager={isManager} inspectionsEnabled={inspectionsEnabled} />

      <div className="permit-apply-layout">
      <div className="shrinkable">
      <PermitTabPanel
        tab={tab}
        permit={permit}
        me={me}
        isManager={isManager}
        inspectionsEnabled={inspectionsEnabled}
        staffUsers={data.staffUsers}
        paymentAsked={paymentAsked}
        onUpdated={onUpdated}
      >
        <OverviewTab
          {...forms}
          {...drafts}
          {...data}
          {...actions}
          permit={permit}
          isManager={isManager}
          amountDue={amountDue}
          outstandingTags={outstandingTags}
          onUpdated={onUpdated}
          showToast={showToast}
        />
      </PermitTabPanel>
      </div>

      <PermitSummary permit={permit} inspectionsEnabled={inspectionsEnabled} />
      </div>
    </div>
  );
}
