import { useState } from "react";
import {
  BookOpen,
  ChevronRight,
  ChevronLeft,
  Search,
  ListFilter,
  FileText,
  MessagesSquare,
} from "lucide-react";
import {
  type Kind,
  type List,
  type Row,
  query,
  label,
  amount,
  stamp,
  relativeTitle,
  statuses,
} from "./domain";
import { useData } from "./api";
import { Feedback, Status } from "./ui";

const filters = {
  support: ["draft", "unprocessed", ...statuses],
  invoice: ["matched", "review", "duplicate", "unprocessed"],
  audit: statuses,
  approval: statuses,
};
const hints = {
  support: "Search customer, subject or intent",
  invoice: "Search invoice or supplier",
  approval: "Search source ID or workflow",
  audit: "Search workflow, source ID or actor",
};
export function Records({
  kind,
  token,
  refresh,
  initial,
  open,
}: {
  kind: Kind;
  token: string;
  refresh: number;
  initial: string;
  open: (r: Row) => void;
}) {
  const [q, search] = useState(""),
    [status, filter] = useState(initial),
    [page, move] = useState(1);
  const { data, error } = useData<List>(
    query(kind, status, page),
    token,
    refresh,
    q,
  );
  const headings =
    kind === "support"
      ? ["Ticket", "Intent", "Order check", "Status"]
      : kind === "invoice"
        ? ["Invoice", "Amount", "Verification", "Workflow"]
        : kind === "audit"
          ? ["Source", "Actor", "Event", "Time"]
          : ["Source", "Proposed action", "Status", "Created"];
  return (
    <section className="card tablecard">
      <header className="flex-wrap gap-3">
        <label className="search">
          <Search />
          <input
            type="search"
            maxLength={100}
            placeholder={hints[kind]}
            aria-label={hints[kind]}
            value={q}
            onChange={(e) => {
              move(1);
              search(e.target.value);
            }}
          />
        </label>
        <label className="period">
          <ListFilter />
          <select
            aria-label="Filter status"
            value={status}
            onChange={(e) => {
              move(1);
              filter(e.target.value);
            }}
          >
            <option value="">All statuses</option>
            {filters[kind].map((s) => (
              <option key={s} value={s}>
                {label(s)}
              </option>
            ))}
          </select>
        </label>
      </header>
      {!data ? (
        <Feedback error={error} />
      ) : !data.items.length ? (
        <Feedback empty="No records found. Try another search or filter." />
      ) : (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {headings.map((h) => (
                  <th key={h}>{h}</th>
                ))}
                <th aria-label="Open" />
              </tr>
            </thead>
            <tbody>
              {data.items.map((r) => {
                const support = kind === "support" || r.kind === "support";
                const Icon = support ? MessagesSquare : FileText;
                return (
                  <tr key={r.event_id ?? r.id} onClick={() => open(r)}>
                    <td>
                      <button className="rowTitle">
                        <div
                          className={"tile " + (support ? "purple" : "blue")}
                        >
                          <Icon />
                        </div>
                        <div>
                          <strong>{relativeTitle(r)}</strong>
                          <small>
                            {r.customer ||
                              r.supplier ||
                              String(r.id).slice(0, 8)}
                          </small>
                        </div>
                      </button>
                    </td>
                    {kind === "support" ? (
                      <>
                        <td>{label(r.intent)}</td>
                        <td>{label(r.verification)}</td>
                        <td>
                          <Status value={r.status} />
                        </td>
                      </>
                    ) : kind === "invoice" ? (
                      <>
                        <td>{amount(r.amount, r.currency)}</td>
                        <td>
                          <Status value={r.status} />
                        </td>
                        <td>{label(r.workflow)}</td>
                      </>
                    ) : (
                      <>
                        <td>
                          {kind === "audit" ? (
                            <span title={r.actor}>{r.actor?.slice(0, 12)}</span>
                          ) : support ? (
                            "Mock reply"
                          ) : (
                            "Mock payable"
                          )}
                        </td>
                        <td>
                          <Status value={r.status} />
                        </td>
                        <td>{stamp(r.created)}</td>
                      </>
                    )}
                    <td>
                      <ChevronRight />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {data && (
        <footer>
          <span>{data.total} records</span>
          <div className="flex gap-2 items-center">
            <button
              aria-label="Previous page"
              className="icon"
              disabled={page <= 1}
              onClick={() => move(page - 1)}
            >
              <ChevronLeft />
            </button>
            {page} / {Math.max(1, Math.ceil(data.total / 12))}
            <button
              aria-label="Next page"
              className="icon"
              disabled={page * 12 >= data.total}
              onClick={() => move(page + 1)}
            >
              <ChevronRight />
            </button>
          </div>
        </footer>
      )}
    </section>
  );
}

export function Knowledge({
  token,
  refresh,
}: {
  token: string;
  refresh: number;
}) {
  const { data, error } = useData<{ code: string; body: string }[]>(
    "/dashboard/policies",
    token,
    refresh,
  );
  const [q, search] = useState("");
  const rows = data?.filter((row) =>
    (row.code + " " + row.body).toLowerCase().includes(q.toLowerCase()),
  );
  return (
    <section className="card">
      <label className="search">
        <Search />
        <input
          type="search"
          placeholder="Search refund policies"
          aria-label="Search policies"
          value={q}
          onChange={(e) => search(e.target.value)}
        />
      </label>
      {!rows?.length ? (
        <Feedback
          error={error}
          empty={data ? "No matching policies." : undefined}
        />
      ) : (
        <div className="articles">
          {rows.map((row) => (
            <article key={row.code}>
              <div className="tile purple">
                <BookOpen />
              </div>
              <h2>
                {row.code.startsWith("damage")
                  ? "Damaged items"
                  : "Standard refunds"}
              </h2>
              <p>{row.body}</p>
              <small>{row.code}</small>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
