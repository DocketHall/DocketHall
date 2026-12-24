import { useEffect, useState } from 'react';
import { publicData } from '../../../core/publicRequest.js';

/** Whether the city has the public assistant turned on. */
export function useAskStatus() {
  const [status, setStatus] = useState({ loaded: false, enabled: false, configured: false });

  useEffect(() => {
    let active = true;
    publicData('/api/ai/public/status', { enabled: false, configured: false })
      .then((data) => {
        if (active) {
          setStatus({
            loaded: true,
            enabled: Boolean(data?.enabled),
            configured: Boolean(data?.configured),
          });
        }
      })
      .catch(() => {
        if (active) {
          setStatus({ loaded: true, enabled: false, configured: false });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return status;
}
