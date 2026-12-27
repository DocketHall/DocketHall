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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { handleTabListKeyDown, tabAttrs, tabPanelAttrs } from '../../core/a11y.js';
import { ROLE_LABELS as ROLE_NAMES, api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import { usePageTitle } from '../../core/pageTitle.js';
import AddUserTab from './AddUserTab.jsx';
import DirectoryTab from './DirectoryTab.jsx';
import GrantsDialog from './GrantsDialog.jsx';
import PasswordBanner from './PasswordBanner.jsx';
import TwoFactorCard from './TwoFactorCard.jsx';
import { useGrants } from './useGrants.js';
import { useNewUserForm } from './useNewUserForm.js';
import { usePermissionCatalog } from './usePermissionCatalog.js';
import { useUsersList } from './useUsersList.js';
import type { UserPayload } from '../../core/types.js';
import type { CatalogPermission, DirectoryUser, TemporaryPassword } from './types.js';

const TAB_TITLES: Record<string, string> = { directory: 'Users Directory', add: 'Add User', security: 'Two-Factor Sign-In' };

interface UsersPageProps {
  me?: UserPayload;
  permissionsCatalog?: CatalogPermission[];
  initialTab?: string;
}

const USERS_TABS = ['directory', 'add', 'security'];
const ROLE_LABELS: Partial<Record<string, string>> = ROLE_NAMES;
const NO_PERMISSIONS: CatalogPermission[] = []; // one array, so effects that depend on the catalog do not rerun

export default function UsersPage({ me, permissionsCatalog = NO_PERMISSIONS, initialTab = '' }: UsersPageProps) {
  const [tab, setTab] = useUrlTab('users', USERS_TABS, 'directory', initialTab);
  usePageTitle(TAB_TITLES[tab]);
  const { users, loadError, loaded, loadUsers } = useUsersList();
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
    permissionsCatalog,
    loadUsers,
    onCreated: (banner) => {
      showPassword(banner);
      setTab('directory');
    },
  });
  const { positions, typePermissions } = form;
  const grants = useGrants({ positions, loadUsers });

  const changeRole = async (u: DirectoryUser, nextRole: string) => {
    const grants = (u.permissions || []).length;
    const ok = await confirmAction({
      title: `Change ${u.username} from ${ROLE_LABELS[u.role] || u.role} to ${ROLE_LABELS[nextRole] || nextRole}?`,
      message: `What they can see and do changes at once.${grants ? ` Their ${grants} extra module grant(s) will be removed.` : ''}`,
      confirmLabel: 'Change User Type',
    });
    if (!ok) return;
    try {
      await api(`/api/users/${u.id}`, { method: 'PATCH', body: JSON.stringify({ role: nextRole }) });
      await loadUsers();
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

      <div className="tabs" role="tablist" aria-label="User management sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'directory'} {...tabAttrs('users', 'directory', tab)} tabIndex={tab === 'directory' ? 0 : -1} type="button" className={`btn sm${tab === 'directory' ? ' active' : ''}`} onClick={() => setTab('directory')}>
          Users Directory ({users.length})
        </button>
        <button role="tab" aria-selected={tab === 'add'} {...tabAttrs('users', 'add', tab)} tabIndex={tab === 'add' ? 0 : -1} type="button" className={`btn sm${tab === 'add' ? ' active' : ''}`} onClick={() => setTab('add')}>
          + Add User
        </button>
        {!me?.is_platform_support && (
          <button role="tab" aria-selected={tab === 'security'} {...tabAttrs('users', 'security', tab)} tabIndex={tab === 'security' ? 0 : -1} type="button" className={`btn sm${tab === 'security' ? ' active' : ''}`} onClick={() => setTab('security')}>
            Two-Factor Sign-In
          </button>
        )}
      </div>
      <div {...tabPanelAttrs('users', tab)}>

      {tab === 'add' && (
        <AddUserTab form={form} groupedPerms={groupedPerms} permissionsCatalog={permissionsCatalog} />
      )}

      {tab === 'security' && !me?.is_platform_support && (
        <TwoFactorCard
          enabled={Boolean(users.find((u) => u.id === me?.id)?.totp_enabled)}
          loaded={users.length > 0}
          onChanged={loadUsers}
        />
      )}

      {tab === 'directory' && (
        <DirectoryTab
          users={users}
          loadError={loadError}
          loaded={loaded}
          loadUsers={loadUsers}
          filters={{ userSearch, setUserSearch, roleFilter, setRoleFilter }}
          me={me}
          rowProps={{ permByKey, openGrantsModal: grants.openGrantsModal, changeRole, showPassword }}
        />
      )}

      </div>
      {grants.grantsUser && (
        <GrantsDialog
          grants={{ ...grants, grantsUser: grants.grantsUser }}
          positions={positions}
          groupedPerms={groupedPerms}
          typePermissions={typePermissions}
          permissionsCatalog={permissionsCatalog}
        />
      )}
    </section>
  );
}
