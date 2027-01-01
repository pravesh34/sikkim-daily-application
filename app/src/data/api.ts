import { FeedMeta, Story } from "../types";

export interface FetchFeedResult {
  notModified: boolean;
  stories?: Story[];
  meta?: FeedMeta;
  etag?: string;
}

function normalizeBase(url: string): string {
  return url.trim().replace(/\/+$/, "");
}

export async function fetchFeed(baseUrl: string, cachedEtag?: string): Promise<FetchFeedResult> {
  const base = normalizeBase(baseUrl);
  if (!base.startsWith("http://") && !base.startsWith("https://")) {
    throw new Error("Invalid server URL");
  }

  const headers: Record<string, string> = { Accept: "application/json" };
  if (cachedEtag) headers["If-None-Match"] = cachedEtag;

  const [metaResp, feedResp] = await Promise.all([
    fetch(`${base}/api/meta.json`, { headers: { Accept: "application/json" } }).catch(() => null),
    fetch(`${base}/api/feed.json`, { headers }),
  ]);

  let meta: FeedMeta | undefined;
  if (metaResp && metaResp.ok) {
    try {
      meta = (await metaResp.json()) as FeedMeta;
    } catch {
      meta = undefined;
    }
  }

  if (feedResp.status === 304) {
    return { notModified: true, meta, etag: cachedEtag };
  }
  if (!feedResp.ok) {
    throw new Error(`Server returned HTTP ${feedResp.status}`);
  }
  const stories = (await feedResp.json()) as Story[];
  const etag = feedResp.headers.get("etag") || undefined;
  return { notModified: false, stories: Array.isArray(stories) ? stories : [], meta, etag };
}
