import { listOf } from '../../../core/loaded.js';
import { usePublicApi } from '../../../core/usePublicApi.js';
import type { PublicAiStatusOut } from '../../../core/apiTypes/index.js';

/** Whether the city has the public assistant turned on. When that cannot be found out, it counts as off. */
export function useAskStatus() {
  const { data, loading } = usePublicApi<PublicAiStatusOut>('/api/ai/public/status');
  return {
    loaded: !loading,
    enabled: Boolean(data?.enabled),
    configured: Boolean(data?.configured),
    outsideSites: listOf(data?.external_search_urls),
  };
}
