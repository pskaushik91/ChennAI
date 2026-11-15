import { useEffect, useState } from "react";
import { App } from "./App";
import { LoginScreen } from "./components/LoginScreen";
import type { Theme } from "./components/ThemeToggle";
import { isAuthenticated, signIn, signOut } from "./session";
import { KEYS, read, write } from "./storage";

function loadTheme(): Theme {
  return read(localStorage, KEYS.theme) === "light" ? "light" : "dark";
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
  // Note this is NOT the pattern `useConversations` uses — `loadConversations()` mints a UUID, so
  // it needs an `initialRef` guard instead. Don't unify the two.
  const [authed, setAuthed] = useState(isAuthenticated);
  const [theme, setTheme] = useState<Theme>(loadTheme);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    write(localStorage, KEYS.theme, theme);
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
