/**
 * The demo sign-in gate's state (P48).
 *
 * This is NOT authentication. Credentials are compared here, in the browser, against two
 * constants; nothing is sent to the API, no endpoint is gated, and no data is partitioned. It
 * exists so the POC presents a realistic landing page. Root rule 10 permits exactly this and
 * nothing more — real authn/authz is Phase 5+.
 *
 * The flag lives in `sessionStorage`, not `localStorage`, so a reload stays signed in but a new
 * tab shows the gate again. With `localStorage` the landing page would become invisible after the
 * first visit, which defeats its only purpose.
 *
 * Kept free of React and of any module-scope storage access so it is safe to import from Node —
 * the Playwright fixture imports SESSION_KEY from here rather than duplicating the literal.
 */

export const SESSION_KEY = "chennai.session.v1";

const DEMO_USERNAME = "test";
const DEMO_PASSWORD = "test";

/**
 * The demo credentials, exported as a test seam so the literals live in exactly one place.
 * Deliberately NOT rendered by the login screen (P48) — they are documented in the repo README.
 */
export const DEMO_CREDENTIALS = { username: DEMO_USERNAME, password: DEMO_PASSWORD };

export function isAuthenticated(): boolean {
  try {
    return sessionStorage.getItem(SESSION_KEY) === "1";
  } catch {
    return false; // storage blocked (private mode, embedded frame) — treat as signed out
  }
}

/**
 * Check the demo credentials and, on success, mark the tab signed in.
 * Returns whether they matched. Never throws, never logs, never stores the password.
 */
export function signIn(username: string, password: string): boolean {
  if (username !== DEMO_USERNAME || password !== DEMO_PASSWORD) return false;
  try {
    sessionStorage.setItem(SESSION_KEY, "1");
  } catch {
    /* storage unavailable — the caller still proceeds, it just won't survive a reload */
  }
  return true;
}

/**
 * Return to the gate. Deliberately does NOT clear conversations or theme: there is no per-user
 * partition, so treating sign-out as a data boundary would misrepresent what the gate does.
 */
export function signOut(): void {
  try {
    sessionStorage.removeItem(SESSION_KEY);
  } catch {
    /* storage unavailable — nothing to clear */
  }
}
