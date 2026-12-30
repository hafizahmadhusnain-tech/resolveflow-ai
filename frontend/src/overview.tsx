import { useState } from "react";
import {
  ArrowUpRight,
  Inbox,
  Files,
  ShieldCheck,
  CircleCheckBig,
  ChevronRight,
  ArrowRight,
  CalendarDays,
  ChartNoAxesCombined,
} from "lucide-react";
import {
  type Page,
  type Row,
  type Summary,
  type List,
  label,
  stamp,
  relativeTitle,
  query,
  statuses,
} from "./domain";
import { Feedback, Status } from "./ui";
import { useData } from "./api";
export const icons = {
  support: Inbox,
  invoice: Files,
  pending: ShieldCheck,
  completed: CircleCheckBig,
};
const colors = ["#7954ee", "#4d8cf7", "#23b7a1", "#ee758b", "#efab42"];
function Breakdown({ counts }: { counts: Summary["counts"] }) {
  const total = statuses.reduce((a, k) => a + (counts[k] || 0), 0);
  let last = 0;
  const segments = statuses.flatMap((k, i) => {
    const size = ((counts[k] || 0) * 360) / total;
    if (!size) return [];
    const start = last;
    last += size;
    return [
      colors[i] + " " + start + "deg " + (last - Math.min(2, size / 8)) + "deg",
      "white " + (last - Math.min(2, size / 8)) + "deg " + last + "deg",
    ];
  });
  return (
    <section className="card">
      <h2>Workflow status</h2>
      <p>All workflows</p>
      <div className="breakdown">
        <div
          className="donut"
          style={{
            background: total
              ? "conic-gradient(" + segments.join(",") + ")"
              : "#efedf7",
          }}
        >
          <div>
            <b>{total}</b>
            <small>Total</small>
          </div>
        </div>
        <div className="legend">
          {statuses.map((k, i) => (
            <div key={k}>
              <i style={{ background: colors[i] }} />
              {label(k)}
              <strong>{counts[k] || 0}</strong>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
function Activity({
  summary,
  days,
  setDays,
}: {
  summary: Summary;
  days: number;
  setDays: (n: number) => void;
}) {
  const { activity, totals } = summary;
  const max = Math.max(
    4,
    ...activity.flatMap((r) => [r.support || 0, r.invoice || 0]),
  );
  const top = Math.ceil(max / 4) * 4;
  const [hover, point] = useState<number>();
  const current = hover !== undefined ? activity[hover] : null;
  return (
    <section className="card chart">
      <div className="flex justify-between items-center flex-wrap gap-2">
        <h2>Workflow activity</h2>
        <label className="period">
          <CalendarDays />
          <select
            aria-label="Activity period"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
          >
            {[7, 14, 30].map((n) => (
              <option key={n} value={n}>
                Last {n} days
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="keys">
        {totals.support !== undefined && (
          <span>
            <i />
            Support
          </span>
        )}
        {totals.invoice !== undefined && (
          <span>
            <i />
            Invoices
          </span>
        )}
        <small>Events · UTC</small>
      </div>
      <div className="plot">
        {[0, 1, 2, 3, 4].map((n) => (
          <div key={n} className="gridline" style={{ top: n * 25 + "%" }}>
            <span>{top - (n * top) / 4}</span>
          </div>
        ))}
        {activity.map((r, i) => {
          const date = new Date(r.date + "T12:00:00Z").toLocaleDateString(
            "en-US",
            { month: "short", day: "numeric", timeZone: "UTC" },
          );
          return (
            <div
              className="bars"
              tabIndex={0}
              key={r.date}
              onMouseLeave={() => point(undefined)}
              onMouseEnter={() => point(i)}
              onFocus={() => point(i)}
              onBlur={() => point(undefined)}
              aria-label={
                date +
                " " +
                (r.support ?? 0) +
                " support and " +
                (r.invoice ?? 0) +
                " invoice events"
              }
            >
              {r.support !== undefined && (
                <b style={{ height: (r.support * 100) / top + "%" }} />
              )}
              {r.invoice !== undefined && (
                <b
                  className="mint"
                  style={{ height: (r.invoice * 100) / top + "%" }}
                />
              )}
              {(days - 1 - i) % Math.ceil(days / 7) === 0 && (
                <span
                  className={
                    (days - 1 - i) % (2 * Math.ceil(days / 7)) ? "minor" : ""
                  }
                >
                  {date}
                </span>
              )}
            </div>
          );
        })}
        {current && (
          <div className="tooltip">
            {current.date} ·{" "}
            {Object.entries(current)
              .slice(1)
              .map(([k, v]) => label(k) + " " + v)
              .join(" · ")}
          </div>
        )}
        {!activity.some((d) => d.invoice || d.support) && (
          <div className="chartEmpty">
            <ChartNoAxesCombined />
            No workflow events in this period
          </div>
        )}
      </div>
    </section>
  );
}
export function Overview({
  summary,
  token,
  refresh,
  days,
  setDays,
  navigate,
  open,
}: {
  summary: Summary;
  token: string;
  refresh: number;
  days: number;
  setDays: (n: number) => void;
  navigate: (page: Page, status?: string) => void;
  open: (row: Row) => void;
}) {
  const { data, error } = useData<List>(query("audit"), token, refresh, "");
  const cards = [
    ["support", "Support tickets", summary.totals.support, "purple"],
    ["invoice", "Invoices", summary.totals.invoice, "blue"],
    ["pending", "Pending approval", summary.counts.pending || 0, "amber"],
    [
      "completed",
      "Completed workflows",
      summary.counts.completed || 0,
      "green",
    ],
  ] as const;
  return (
    <>
      <div className="metrics">
        {cards.map(([key, title, value, color]) => {
          const Icon = icons[key];
          return (
            value !== undefined && (
              <button
                className="card metric"
                key={key}
                onClick={() =>
                  key === "support" || key === "invoice"
                    ? navigate(key)
                    : navigate("approval", key)
                }
              >
                <div className={"tile " + color}>
                  <Icon />
                </div>
                <div>
                  <small>{title}</small>
                  <b>{value.toLocaleString()}</b>
                </div>
                <ArrowUpRight />
              </button>
            )
          );
        })}
      </div>
      <div className="graphs">
        <Activity summary={summary} days={days} setDays={setDays} />
        <Breakdown counts={summary.counts} />
      </div>
      <section className="card tablecard">
        <header>
          <h2>Recent activity</h2>
          <button className="link" onClick={() => navigate("audit")}>
            View audit log <ArrowRight />
          </button>
        </header>
        {!data || !data.items.length ? (
          <Feedback
            error={error}
            empty={
              data ? "Start a workflow to see its history here." : undefined
            }
          />
        ) : (
          data.items.slice(0, 5).map((r) => {
            const Icon = icons[r.kind!];
            return (
              <button
                className="recent"
                onClick={() => open(r)}
                key={r.event_id}
              >
                <div
                  className={
                    "tile " + (r.kind === "invoice" ? "blue" : "purple")
                  }
                >
                  <Icon />
                </div>
                <strong>{relativeTitle(r)}</strong>
                <Status value={r.status} />
                <small>{stamp(r.created)}</small>
                <ChevronRight />
              </button>
            );
          })
        )}
      </section>
    </>
  );
}
