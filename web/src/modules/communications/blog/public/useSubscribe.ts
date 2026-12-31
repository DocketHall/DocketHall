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

import { useState, type FormEvent } from 'react';
import { publicFetch } from '../../../../core/publicFetch.js';
import type { SubscribeOut } from '../../../../core/apiTypes/index.js';

export function useSubscribe() {
  const [subOpen, setSubOpen] = useState(false);
  const [subEmail, setSubEmail] = useState('');
  const [subBusy, setSubBusy] = useState(false);
  const [subMsg, setSubMsg] = useState({ text: '', isError: false });

  const handleSubscribe = async (e: FormEvent) => {
    e.preventDefault();
    if (subBusy) return;
    setSubBusy(true);
    setSubMsg({ text: '', isError: false });
    try {
      const res = await publicFetch<SubscribeOut>('/api/subscriptions/subscribe', {
        body: { email: subEmail.trim(), topics: ['blog'] },
      });
      const sent = res.email_sent !== false;
      if (sent) setSubEmail('');
      setSubMsg({ text: res.message || 'Subscribed to blog email alerts.', isError: !sent });
    } catch (err) {
      setSubMsg({ text: (err as Error /* publicFetch throws nothing else */).message, isError: true });
    } finally {
      setSubBusy(false);
    }
  };

  return { subOpen, setSubOpen, handleSubscribe, subEmail, setSubEmail, subBusy, subMsg };
}
