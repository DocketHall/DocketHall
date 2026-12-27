import { useEffect, useState } from 'react';
import { publicFetch } from '../../../core/publicFetch.js';

/** Whether the city has the public assistant turned on. */
export function useAskStatus() {
  const [status, setStatus] = useState({ loaded: false, enabled: false, configured: false, outsideSites: [] as string[] });

  useEffect(() => {
    let active = true;
    publicFetch('/api/ai/public/status')
      .then((data) => {
        if (active) {
          setStatus({
            loaded: true,
            enabled: Boolean(data?.enabled),
            configured: Boolean(data?.configured),
            outsideSites: Array.isArray(data?.external_search_urls) ? data.external_search_urls : [],
          });
        }
      })
      .catch(() => {
        if (active) {
          setStatus({ loaded: true, enabled: false, configured: false, outsideSites: [] });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return status;
}
