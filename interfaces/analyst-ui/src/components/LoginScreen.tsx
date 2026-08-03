import { useState } from "react";

/**
 * The demo sign-in landing page (P48).
 *
 * Presentational: it collects two fields and hands them to `onSubmit`, which returns whether they
 * were accepted.
 *
 * Deliberately minimal by product decision: neither the demo credentials nor an explanatory
 * "this is not authentication" note is rendered. That the gate is cosmetic and guards nothing is
 * recorded in `README.md`, `interfaces/CLAUDE.md` requirement 12, and decision P48 — not on screen.
 * The fictional-demo disclaimer stays, because UI requirement 10 makes it binding on every screen.
 */
export function LoginScreen({
  onSubmit,
}: {
  onSubmit: (username: string, password: string) => boolean;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (onSubmit(username, password)) return;
    setError("Incorrect username or password.");
    setPassword(""); // clear only the password, so a typo in it doesn't cost the username too
  }

  return (
    <div className="login-shell">
      <main className="login-card" aria-labelledby="login-title">
        <span className="brand-mark" aria-hidden="true">
          <i className="dot dot-amber" />
          <i className="dot dot-blue" />
          <i className="dot dot-purple" />
        </span>
        <h1 className="login-title" id="login-title">
          ChennAI
        </h1>
        <p className="login-sub">Counterparty Credit Risk Assistant — Bank of Madras</p>

        <form className="login-form" onSubmit={submit} noValidate>
          <div className="login-field">
            <label className="login-label" htmlFor="login-username">
              Username
            </label>
            <input
              className="login-input"
              id="login-username"
              name="username"
              type="text"
              autoComplete="username"
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </div>

          <div className="login-field">
            <label className="login-label" htmlFor="login-password">
              Password
            </label>
            <input
              className="login-input"
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          {/* Rendered only when there is something to announce — a permanently present empty live
              region is a classic screen-reader and axe failure. */}
          {error && (
            <p className="login-error" role="alert">
              {error}
            </p>
          )}

          <button className="send login-submit" type="submit">
            Sign in
          </button>
        </form>

        <div className="disclaimer">
          Fictional demo — “Bank of Madras”, all counterparties, and all figures are invented. Not
          financial advice or a credit decision.
        </div>
      </main>
    </div>
  );
}
