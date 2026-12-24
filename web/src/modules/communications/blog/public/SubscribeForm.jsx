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
import BusyButton from '../../../../core/BusyButton.jsx';

export default function SubscribeForm({ handleSubscribe, subEmail, setSubEmail, subBusy, subMsg }) {
  return (
    <form
      onSubmit={handleSubscribe}
      className="u-bg-slate-50 u-border-1px-solid-slate-300 u-radius-8px u-p-p75rem-p9rem u-mb-75"
    >
      <div className="row u-items-center u-gap-50">
        <label className="labelled-field">
          <span>Enter your email</span>
          <input aria-label="Enter your email for new blog post alerts"
            type="email"
            autoComplete="email"
            required
            placeholder="Enter your email for new blog post alerts…"
            value={subEmail}
            onChange={(e) => setSubEmail(e.target.value)}
            className="u-grow u-minw-220px"
          />
        </label>
        <BusyButton type="submit" className="btn sm primary" busy={subBusy}>
          {subBusy ? 'Subscribing…' : 'Subscribe'}
        </BusyButton>
      </div>
      {subMsg.text && (
        <div className={subMsg.isError ? 'error-msg' : 'ok-msg'} role={subMsg.isError ? 'alert' : 'status'}>
          {subMsg.text}
        </div>
      )}
    </form>
  );
}
