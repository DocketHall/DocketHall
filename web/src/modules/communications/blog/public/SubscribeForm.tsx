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
import RequiredMark from '../../../../core/RequiredMark.jsx';
import BusyButton from '../../../../core/BusyButton.jsx';
import FormError from '../../../../core/FormError.jsx';
import SentConfirmation from '../../../../core/SentConfirmation.jsx';
import type { useSubscribe } from './useSubscribe.js';
import { EMAIL_LENGTH } from '../../../../core/contactLimits.js';

type SubscribeFormProps = Omit<ReturnType<typeof useSubscribe>, 'subOpen' | 'setSubOpen'>;

export default function SubscribeForm({ handleSubscribe, subEmail, setSubEmail, subBusy, subMsg }: SubscribeFormProps) {
  return (
    <form
      onSubmit={handleSubscribe}
      className="surface box-pad gap-below"
    >
      <div className="row inline-row">
        <label className="labelled-field">
          <span>Enter your email for new blog post alerts<RequiredMark /></span>
          <input
            type="email"
            maxLength={EMAIL_LENGTH}
            autoComplete="email"
            required
            value={subEmail}
            onChange={(e) => setSubEmail(e.target.value)}
            className="field-lg"
          />
        </label>
        <BusyButton type="submit" className="btn sm primary" busy={subBusy}>
          {subBusy ? 'Subscribing…' : 'Subscribe'}
        </BusyButton>
      </div>
      <FormError error={subMsg.isError ? subMsg.text : null} />
      {subMsg.text && !subMsg.isError && <SentConfirmation heading={subMsg.text} />}
    </form>
  );
}
