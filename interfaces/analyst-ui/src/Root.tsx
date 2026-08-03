import { useEffect, useState } from "react";
import { App } from "./App";
import { LoginScreen } from "./components/LoginScreen";
import type { Theme } from "./components/ThemeToggle";
import { isAuthenticated, signIn, signOut } from "./session";

const THEME_KEY = "chennai.theme";

function loadTheme(): Theme {
  try {
    return localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

/**
 * The demo sign-in gate (P48): renders the landing page or the chat.
 *
 * Theme lives HERE rather than in `App` on purpose. The `data-theme` effect used to sit inside
 * `App`, which is not mounted while the gate is showing — so the landing page would have rendered
 * with no theme applied at all (wrong colours for a light-theme user, and no way to axe-scan it in
 * light). Everything else about theming is unchanged: same `<html data-theme>` write, same storage
 * key, same toggle button inside `App`.
 */
export function Root() {
  // A plain lazy initializer is safe under StrictMode here because reading the flag is idempotent.
  // Note this is NOT the pattern `App` uses for conversations — `loadConversations()` mints a UUID,
  // so it needs the `initialRef` guard instead. Don't unify the two.
  const [authed, setAuthed] = useState(isAuthenticated);
  const [theme, setTheme] = useState<Theme>(loadTheme);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      /* storage unavailable — theme still applies in-memory */
    }
  }, [theme]);

  const toggleTheme = () => setTheme((t) => (t === "dark" ? "light" : "dark"));

  if (!authed) {
    return (
      <LoginScreen
        onSubmit={(username, password) => {
          const ok = signIn(username, password);
          if (ok) setAuthed(true);
          return ok;
        }}
      />
    );
  }

  return (
    <App
      theme={theme}
      onToggleTheme={toggleTheme}
      onSignOut={() => {
        signOut();
        setAuthed(false);
      }}
    />
  );
}
