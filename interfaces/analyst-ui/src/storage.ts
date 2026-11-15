/**
 * Browser storage: every key the UI persists, and reads/writes that never throw (T6.3, R-12).
 *
 * The key VALUES are a compatibility contract — changing one orphans what existing users already
 * stored, so `storage.test.ts` pins them. Storage can be unavailable (private mode, an embedded
 * frame, a full quota); every helper degrades to "nothing stored" instead of throwing.
 *
 * Free of React and of module-scope storage access, so Node can import it (the Playwright fixture
 * reaches SESSION_KEY through `session.ts`).
 */

export const KEYS = {
  conversations: "chennai.conversations.v2",
  theme: "chennai.theme",
  session: "chennai.session.v1",
} as const;

/** The stored string, or null when absent or storage is unavailable. */
export function read(store: Storage, key: string): string | null {
  try {
    return store.getItem(key);
  } catch {
    return null;
  }
}

/** The stored JSON value, or `fallback` when absent, unparseable, or storage is unavailable. */
export function readJSON<T>(store: Storage, key: string, fallback: T): T {
  const raw = read(store, key);
  if (raw === null) return fallback;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

/** Store a string. Never throws: the app keeps working in memory without persistence. */
export function write(store: Storage, key: string, value: string): void {
  try {
    store.setItem(key, value);
  } catch {
    /* storage unavailable — state still applies in-memory */
  }
}

/** Remove a key. Never throws. */
export function remove(store: Storage, key: string): void {
  try {
    store.removeItem(key);
  } catch {
    /* storage unavailable — nothing to clear */
  }
}
