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

import React from 'react';
import { createRoot } from 'react-dom/client';
import '../app.css';
import { ToastProvider } from './core/toast.jsx';
import { findAdminPage } from './admin/routes.js';
import CoreShell from './core/CoreShell.jsx';
import ErrorBoundary from './core/ErrorBoundary.jsx';
import { watchRequiredFields } from './core/emptyRequiredFields.js';
import { watchForUpdates } from './core/siteUpdated.js';

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  });
}

watchForUpdates();
watchRequiredFields();

createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <ToastProvider>
        <CoreShell findAdminPage={findAdminPage} />
      </ToastProvider>
    </ErrorBoundary>
  </React.StrictMode>,
);
