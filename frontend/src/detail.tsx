import { useState } from "react";
import { ArrowRight, Check, UploadCloud } from "lucide-react";
import {
  type Row,
  type Draft,
  type Report,
  type Session,
  type Run,
  type Review,
  amount,
  label,
  stamp,
  relativeTitle,
} from "./domain";
import { request, useData } from "./api";
import { Dialog, Pair, Feedback, Status } from "./ui";
export type Panel =
  | { type: "support" | "invoice"; row: Row }
  | { type: "workflow"; id: string }
  | { type: "upload" | "gmail" | "sample" };
type Act = (fn: () => Promise<Panel>) => void;

function Invoice({ report: r }: { report: Report }) {
  const d = r.document;
  return (
    <article>
      <div className="flex justify-between items-center">
        <h3>{d.number}</h3>
        <Status value={r.status} />
      </div>
      <Pair name="Supplier">
        {d.name} · {d.supplier}
      </Pair>
      <Pair name="Supplier check">
        {r.verified_supplier ? "Verified" : "Review required"}
      </Pair>
      <Pair name="Order">{d.po}</Pair>
      <Pair name="Issued">{d.issued}</Pair>
      <Pair name="Receipts">{r.receipt_numbers.join(", ") || "None"}</Pair>
      <Pair name="Extraction">
        {r.ocr_pages.length
          ? "OCR pages " + r.ocr_pages.join(", ")
          : "PDF text"}
      </Pair>
      <h3>Invoice lines</h3>
      {d.items.map((item, i) => (
        <Pair
          key={i}
          name={item.sku + " · " + item.quantity + " × " + item.unit_price}
        >
          {amount(item.amount, d.currency)}
        </Pair>
      ))}
      <Pair name="Subtotal">{amount(d.subtotal, d.currency)}</Pair>
      <Pair name="Tax">{amount(d.tax, d.currency)}</Pair>
      <Pair name="Invoice total">{amount(d.total, d.currency)}</Pair>
      <Pair name="Expected total">
        {amount(r.expected_total, r.expected_currency)}
      </Pair>
      <h3>Discrepancies ({r.differences.length})</h3>
      {r.differences.map((issue, i) => (
        <div key={i} className="notice">
          <strong>
            {label(issue.code)} {issue.sku}
          </strong>
          <p>
            Expected {issue.expected} · Actual {issue.actual}
            {issue.variance !== null ? " · Variance " + issue.variance : ""}
          </p>
        </div>
      ))}
    </article>
  );
}
function Evidence({
  kind,
  id,
  token,
}: {
  kind: "support" | "invoice";
  id: number;
  token: string;
}) {
  const { data, error } = useData<Draft | Report[]>(
    kind === "support"
      ? "/support/drafts/" + id
      : "/invoices/" + id + "/reports",
    token,
  );
  if (!data) return <Feedback error={error} />;
  if (Array.isArray(data))
    return (
      <>
        {data.map((report, i) => (
          <Invoice key={i} report={report} />
        ))}
      </>
    );
  if (data.analysis.flagged) {
    return (
      <p className="notice" role="alert">
        This message contains possible instructions for the system. Automation
        is blocked. Review the original message in the source mailbox.
      </p>
    );
  }
  return (
    <>
      <Pair name="Intent">{label(data.analysis.intent)}</Pair>
      <Pair name="Order references">
        {data.analysis.orders.join(", ") || "None"}
      </Pair>
      <Pair name="Verification">{label(data.verification)}</Pair>
      <Pair name="Policy">{data.policy_code || "None"}</Pair>
      <h3>Suggested reply</h3>
      <blockquote>{data.reply}</blockquote>
      <small>Draft only · No email sent</small>
    </>
  );
}
function Workflow({
  id,
  session,
  act,
}: {
  id: string;
  session: Session;
  act: Act;
}) {
  const path = "/workflows/" + id;
  const showcase = session.config.mode === "showcase";
  const { data, error } = useData<Review>(
    showcase ? "/dashboard/history/" + id : path + "/review", session.token,
  );
  const [confirm, setConfirm] = useState("");
  if (!data) return <Feedback error={error} />;
  const w = data.workflow;
  const admin = session.user.role === "admin";
  const independent =
    session.config.mode === "demo" ||
    data.history[0]?.actor !== session.user.id;
  function submit(choice: string) {
    act(async () => {
      await request(
        path + (choice === "resume" ? "/resume" : "/decision"),
        session.token,
        choice === "resume"
          ? {}
          : { decision: choice, fingerprint: w.fingerprint },
      );
      return { type: "workflow", id };
    });
  }
  return (
    <>
      <Pair name={label(w.kind) + " #" + w.source_id}>
        <Status value={w.status} />
      </Pair>
      <h3>{label(w.action)}</h3>
      {Object.entries(data.proposal).map(([key, value]) => (
        <Pair key={key} name={label(key)}>
          {value}
        </Pair>
      ))}
      <details>
        <summary>
          View {w.kind === "invoice" ? "verification reports" : "support draft"}
        </summary>
        <Evidence kind={w.kind} id={w.source_id} token={session.token} />
      </details>
      {!showcase && !data.current && (
        <p className="notice">
          {label(w.reason || "Source changed or no longer eligible")}. Execution
          is blocked.
        </p>
      )}
      <h3>Audit history</h3>
      {data.history.map((e, i) => (
        <div className="history" key={i}>
          <Status value={e.status} />
          <span>{e.actor}</span>
          <small>{stamp(e.at)}</small>
        </div>
      ))}
      <small className="break-all">{w.id}</small>
      {data.executed && (
        <>
          <h3>Recorded mock action</h3>
          {Object.entries(data.executed).map(([key, value]) => (
            <Pair key={key} name={label(key)}>
              {value}
            </Pair>
          ))}
        </>
      )}
      {w.status === "pending" && (!admin || !independent) && (
        <p className="notice">
          {showcase ? "Read-only sample. Decisions are disabled." : "An independent administrator must review this request."}
        </p>
      )}
      {confirm ? (
        <div className="confirm">
          <p>
            {confirm === "reject"
              ? "Reject this request permanently?"
              : confirm === "approve"
                ? "I reviewed the source and authorize this mock action."
                : "Resume and record the approved mock action?"}
          </p>
          <div className="actions">
            <button onClick={() => setConfirm("")}>Cancel</button>
            <button className="primary" onClick={() => submit(confirm)}>
              Confirm{" "}
              {confirm === "approve"
                ? "approval"
                : confirm === "reject"
                  ? "rejection"
                  : "resume"}
            </button>
          </div>
        </div>
      ) : (
        <div className="actions">
          {w.status === "pending" && admin && independent && (
            <>
              <button className="danger" onClick={() => setConfirm("reject")}>
                Reject
              </button>
              <button
                disabled={!data.current}
                className="primary"
                onClick={() => setConfirm("approve")}
              >
                <Check />
                Approve
              </button>
            </>
          )}
          {!showcase && w.status === "approved" && (
            <button className="primary" onClick={() => setConfirm("resume")}>
              Resume workflow
              <ArrowRight />
            </button>
          )}
        </div>
      )}
    </>
  );
}
function Gmail({ token, act }: { token: string; act: Act }) {
  const { data, error } = useData<string[]>("/support/gmail", token);
  if (!data?.length)
    return (
      <Feedback error={error} empty={data ? "No inbox messages." : undefined} />
    );
  return (
    <>
      <p>Choose a Gmail message to import by ID. Attachments are ignored.</p>
      {data.map((id) => (
        <button
          className="recent"
          key={id}
          onClick={() =>
            act(async () => {
              const draft = await request<Draft>(
                "/support/gmail/" + encodeURIComponent(id),
                token,
                {},
              );
              return {
                type: "support",
                row: { id: draft.ticket_id, status: "draft", created: null },
              };
            })
          }
        >
          {id}
          <ArrowRight />
        </button>
      ))}
    </>
  );
}
export function Detail({
  panel,
  session,
  close,
  done,
}: {
  panel: Panel;
  session: Session;
  close: () => void;
  done: (next: Panel) => void;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [file, setFile] = useState<File>();
  const { token } = session;
  async function act(fn: () => Promise<Panel>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      done(await fn());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const row = "row" in panel ? panel.row : null;
  const title = row
    ? relativeTitle(row)
    : panel.type === "workflow"
      ? "Workflow review"
      : panel.type === "upload"
        ? "Verify invoice"
        : panel.type === "gmail"
          ? "Import from Gmail"
          : "Import sample ticket";
  return (
    <Dialog title={title} close={close} busy={busy}>
      <fieldset disabled={busy}>
        {panel.type === "workflow" && (
          <Workflow id={panel.id} session={session} act={act} />
        )}
        {panel.type === "gmail" && <Gmail token={token} act={act} />}
        {panel.type === "sample" && (
          <>
            <p>
              Import the synthetic refund request for order ORD-1001. Repeat
              imports open the same draft.
            </p>
            <button
              className="primary mt-5"
              onClick={() =>
                act(async () => {
                  const draft = await request<Draft>(
                    "/support/demo",
                    token,
                    {},
                  );
                  return {
                    type: "support",
                    row: {
                      id: draft.ticket_id,
                      status: "draft",
                      created: null,
                    },
                  };
                })
              }
            >
              Open sample draft
              <ArrowRight />
            </button>
          </>
        )}
        {panel.type === "upload" && (
          <>
            <label className="drop">
              <UploadCloud />
              Select an invoice PDF
              <input
                type="file"
                accept="application/pdf"
                onChange={(e) => setFile(e.target.files?.[0])}
              />
            </label>
            <small>English labeled PDF · 5 MiB · 5 pages maximum</small>
            {file && file.size > 5242880 && (
              <p className="error">File exceeds 5 MiB.</p>
            )}
            <button
              className="primary mt-5"
              disabled={!file || file.size > 5242880}
              onClick={() =>
                act(async () => {
                  const report = await request<Report>(
                    "/invoices/verify",
                    token,
                    file,
                  );
                  return {
                    type: "invoice",
                    row: {
                      id: report.invoice_id,
                      number: report.document.number,
                      status: report.status,
                      created: null,
                    },
                  };
                })
              }
            >
              Verify PDF
              <ArrowRight />
            </button>
          </>
        )}
        {row && (panel.type === "support" || panel.type === "invoice") && (
          <>
            {row.customer && <Pair name="Customer">{row.customer}</Pair>}
            {row.status === "unprocessed" ? (
              <>
                <p>
                  No processing history is available for this legacy record.
                </p>
                {row.amount && (
                  <Pair name={row.supplier || "Total"}>
                    {amount(row.amount, row.currency)}
                  </Pair>
                )}
              </>
            ) : (
              <>
                <Evidence kind={panel.type} id={Number(row.id)} token={token} />
                {(row.run || session.config.mode !== "showcase") && <div className="actions">
                  <button
                    className="primary"
                    onClick={() =>
                      act(async () => {
                        const id =
                          row.run ||
                          (
                            await request<Run>("/workflows", token, {
                              kind: panel.type,
                              source_id: row.id,
                            })
                          ).id;
                        return { type: "workflow", id };
                      })
                    }
                  >
                    {row.run ? "Review workflow" : "Start or open workflow"}
                    <ArrowRight />
                  </button>
                </div>}
              </>
            )}
          </>
        )}
      </fieldset>
      {busy && <Feedback />}
      {error && (
        <p className="error mt-4" role="alert">
          {error}
        </p>
      )}
    </Dialog>
  );
}
