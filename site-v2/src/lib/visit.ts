/** Asks the backend once and shares the answer between components and between the pages of a visit. */
const TTL_MS = 60_000;
const PREFIX = "raye-visit:";

type Entry = { at: number; answer: Promise<unknown> };

declare global {
  // also read by assets/v1.js, so the join form reuses the header's question
  interface Window { rayeVisit?: Record<string, Entry> }
}

function arrivedFromThisSite() {
  const [nav] = performance.getEntriesByType("navigation") as PerformanceNavigationTiming[];
  // a reload, or a way back from the account site, always asks again
  return nav?.type !== "reload" && document.referrer.startsWith(location.origin + "/");
}

function read(url: string): { at: number; data: unknown } | null {
  try {
    if (!arrivedFromThisSite()) return null;
    const stored = JSON.parse(sessionStorage.getItem(PREFIX + url) ?? "null");
    return stored && Date.now() - stored.at < TTL_MS ? stored : null;
  } catch { return null; }
}

/** `keep` says whether the answer may stay in the tab for the next page. */
export function ask<T>(url: string, keep: (data: T) => boolean): Promise<T> {
  const all = (window.rayeVisit ??= {});
  const known = all[url];
  if (known && Date.now() - known.at < TTL_MS) return known.answer as Promise<T>;
  const stored = read(url);
  if (stored) {
    all[url] = { at: stored.at, answer: Promise.resolve(stored.data) };
    return all[url].answer as Promise<T>;
  }
  const answer = fetch(url, { credentials: "same-origin", cache: "no-store" })
    .then((r) => (r.ok ? (r.json() as Promise<T>) : Promise.reject(new Error(String(r.status)))))
    .then((data) => {
      try {
        if (keep(data)) sessionStorage.setItem(PREFIX + url, JSON.stringify({ at: Date.now(), data }));
        else sessionStorage.removeItem(PREFIX + url);
      } catch { /* storage blocked: the next page asks again */ }
      return data;
    })
    .catch((error) => { delete all[url]; throw error; });
  all[url] = { at: Date.now(), answer };
  return answer;
}

/** After signing in or out, or changing a review. */
export function forget(...urls: string[]) {
  for (const url of urls) {
    delete window.rayeVisit?.[url];
    try { sessionStorage.removeItem(PREFIX + url); } catch { /* storage blocked */ }
  }
}

if (typeof document !== "undefined") {
  document.addEventListener("click", (event) => {
    const link = (event.target as Element).closest?.('a[href*="/api/site/auth/"], a[href*="account.rayelinux.com"]');
    if (link) forget("/api/site/me");
  }, true);
}
