import type { ChatResponse } from "../types";

type BadgeKind = "breach" | "warning" | "limitation" | "stale";

interface Badge {
  kind: BadgeKind;
  label: string;
}

export function deriveBadges(r: ChatResponse): Badge[] {
  const badges: Badge[] = [];
  // Severity is computed server-side from the grounded utilization VALUES (not from
  // free-text), so a summary that merely mentions "BREACH" cannot trigger a false badge.
  if (r.severity === "BREACH") badges.push({ kind: "breach", label: "BREACH" });
  else if (r.severity === "WARNING") badges.push({ kind: "warning", label: "WARNING" });
  if (r.error_state || r.limitations.length > 0) {
    badges.push({ kind: "limitation", label: "LIMITATION" });
  }
  if (r.data_quality === "STALE") badges.push({ kind: "stale", label: "STALE DATA" });
  return badges;
}

export function Badges({ response }: { response: ChatResponse }) {
  const badges = deriveBadges(response);
  if (badges.length === 0) return null;
  return (
    <div className="badges">
      {badges.map((b, i) => (
        <span key={i} className={`badge badge-${b.kind}`}>
          {b.label}
        </span>
      ))}
    </div>
  );
}
