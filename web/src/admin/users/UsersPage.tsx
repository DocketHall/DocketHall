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

import React, { useState } from 'react';
import TabList from '../../core/TabList.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { tabPanelAttrs } from '../../core/a11y.js';
import { ROLE_LABELS as ROLE_NAMES, api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { listOf, refresh } from '../../core/loaded.js';
import { useRows } from '../../core/useApi.js';
import { useTab } from '../../core/address.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { usePageTitle } from '../../core/pageTitle.js';
import AccessTokensTab from './AccessTokensTab.jsx';
import AddUserTab from './AddUserTab.jsx';
import DirectoryTab from './DirectoryTab.jsx';
import GrantsDialog from './GrantsDialog.jsx';
import PasswordBanner from './PasswordBanner.jsx';
import TwoFactorCard from '../../core/myAccount/TwoFactorCard.jsx';
import { useNewUserForm } from './useNewUserForm.js';
import { usePermissionCatalog } from './usePermissionCatalog.js';
import { usePositions } from './usePositions.js';
import type { UserPayload } from '../../core/types.js';
import type { StaffAccountOut } from '../../core/apiTypes/index.js';
import type { CatalogPermission, DirectoryUser, TemporaryPassword } from './types.js';
import { counted } from '../../core/words.js';

const TAB_TITLES: Record<string, string> = { directory: 'Users Directory', add: 'Add User', security: 'Two-Factor Sign-In', tokens: 'Access Tokens' };

interface UsersPageProps {
  me?: UserPayload & { personal_access_tokens_enabled?: boolean };
  permissionsCatalog?: CatalogPermission[];
}

const USERS_TABS = ['directory', 'add', 'security', 'tokens'];
const ROLE_LABELS: Partial<Record<string, string>> = ROLE_NAMES;
const NO_PERMISSIONS: CatalogPermission[] = [];

export default function UsersPage({ me, permissionsCatalog = NO_PERMISSIONS }: UsersPageProps) {
  const [tab, setTab] = useTab('users', USERS_TABS);
  usePageTitle(TAB_TITLES[tab]);
  const directory = useRows<StaffAccountOut>('/api/users');
  const users: DirectoryUser[] = listOf(directory.data);
  const [pwBanner, setPwBanner] = useState<TemporaryPassword | null>(null);
  const [copied, setCopied] = useState(false);
  const [userSearch, setUserSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const showToast = useToast();
  const { groupedPerms, permByKey } = usePermissionCatalog(permissionsCatalog);

  const showPassword = (banner: TemporaryPassword) => {
    setPwBanner(banner);
    setCopied(false);
  };
  const form = useNewUserForm({
    onCreated: (banner) => {
      showPassword(banner);
      setTab('directory');
    },
  });
  const { positions, typePermissions, failed } = usePositions();
  // The account as it was when its permissions were opened.
  const [grantsUser, setGrantsUser] = useState<DirectoryUser | null>(null);
  const closeGrants = () => setGrantsUser(null);
  // An administrator has every permission, so there is nothing to grant.
  useEditAddress('grants', {
    rows: users.filter((u) => u.role !== 'admin'), editingId: grantsUser?.id, open: setGrantsUser, close: closeGrants,
  });

  const changeRole = async (u: DirectoryUser, nextRole: string) => {
    const grants = (u.permissions || []).length;
    const ok = await confirmAction({
      title: `Change ${u.username} from ${ROLE_LABELS[u.role] || u.role} to ${ROLE_LABELS[nextRole] || nextRole}?`,
      message: `What they can see and do changes at once.${grants ? ` Their ${counted(grants, 'extra module grant')} will be removed.` : ''}`,
      confirmLabel: 'Change User Type',
    });
    if (!ok) return;
    try {
      await api(`/api/users/${u.id}`, { method: 'PATCH', body: JSON.stringify({ role: nextRole }) });
      await refresh('/api/users');
    } catch (error) {
      showToast((error as Error).message, 'error');
    }
  };

  return (
    <section id="section-users">
      <h1>Manage Users</h1>

      {pwBanner && (
        <PasswordBanner pwBanner={pwBanner} copied={copied} setCopied={setCopied} onDismiss={() => setPwBanner(null)} />
      )}

      <TabList
        label="User management sections"
        prefix="users"
        tab={tab}
        onTab={setTab}
        tabs={[
          ['directory', `Users Directory (${users.length})`],
          ['add', '+ Add User'],
          !me?.is_platform_support && ['security', 'Two-Factor Sign-In'],
          me?.personal_access_tokens_enabled && ['tokens', 'Access Tokens'],
        ]}
      />
      <div {...tabPanelAttrs('users', tab)}>

      {tab === 'add' && (
        <AddUserTab
          form={form}
          positions={positions}
          positionsFailed={failed}
          typePermissions={typePermissions}
          groupedPerms={groupedPerms}
          permissionsCatalog={permissionsCatalog}
        />
      )}

      {tab === 'security' && !me?.is_platform_support && (
        <TwoFactorCard
          enabled={Boolean(users.find((u) => u.id === me?.id)?.totp_enabled)}
          loaded={users.length > 0}
          onChanged={() => refresh('/api/users')}
        />
      )}

      {tab === 'tokens' && me?.personal_access_tokens_enabled && <AccessTokensTab />}

      {tab === 'directory' && (
        <DirectoryTab
          users={users}
          loadError={directory.error}
          loaded={Boolean(directory.data)}
          onRetry={directory.reload}
          filters={{ userSearch, setUserSearch, roleFilter, setRoleFilter }}
          me={me}
          rowProps={{ permByKey, openGrantsModal: setGrantsUser, changeRole, showPassword }}
        />
      )}

      </div>
      {grantsUser && (
        <GrantsDialog
          key={grantsUser.id}
          account={grantsUser}
          onClose={closeGrants}
          positions={positions}
          groupedPerms={groupedPerms}
          typePermissions={typePermissions}
          permissionsCatalog={permissionsCatalog}
        />
      )}
    </section>
  );
}
