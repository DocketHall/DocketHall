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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import type ReauthDialog from './ReauthDialog.jsx';
import { setReauthHandler } from './api.js';

/**
 * Mounted once at app root. Sensitive endpoints refuse sessions whose password was not
 * confirmed recently; `api()` opens this dialog on that refusal and retries on success.
 */
export default function ReauthDialogHost() {
  // The dialog itself, while it is open. Its code is fetched when it is first needed.
  const [Dialog, setDialog] = useState<typeof ReauthDialog | null>(null);
  const resolverRef = useRef<((ok: boolean) => void) | null>(null);

  const finish = useCallback((ok: boolean) => {
    const resolve = resolverRef.current;
    resolverRef.current = null;
    setDialog(null);
    resolve?.(ok);
  }, []);

  useEffect(() => {
    const unregister = setReauthHandler(async () => {
      const { default: Loaded } = await import('./ReauthDialog.jsx');
      return new Promise<boolean>((resolve) => {
        resolverRef.current = resolve;
        setDialog(() => Loaded);
      });
    });
    return () => {
      unregister();
      resolverRef.current?.(false);
      resolverRef.current = null;
    };
  }, []);

  return Dialog && <Dialog onDone={finish} />;
}
