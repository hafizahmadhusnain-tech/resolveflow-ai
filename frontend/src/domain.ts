export type Role = "admin" | "finance" | "support" | "viewer";
export type Page =
  "overview" | "support" | "invoice" | "approval" | "knowledge" | "audit";
export type Kind = Exclude<Page, "overview" | "knowledge">;
export type User = { role: Role; id: string };
export type Config = {
  mode: "demo" | "supabase" | "showcase";
  origin: string | null;
  publishable: string | null;
};
export type Session = { user: User; token: string; config: Config };
export type Row = {
  id: number | string;
  created: string | null;
  status: string;
  kind?: "invoice" | "support";
  source_id?: number;
  actor?: string;
  event_id?: number;
  run?: string;
  subject?: string;
  customer?: string;
  intent?: string;
  verification?: string;
  number?: string;
  supplier?: string;
  currency?: string;
  amount?: string;
  workflow?: string;
  reason?: string;
};
export type List = { items: Row[]; total: number };
export type Summary = {
  totals: { support?: number; invoice?: number };
  counts: Record<string, number>;
  activity: { date: string; support?: number; invoice?: number }[];
};
export type Draft = {
  ticket_id: number;
  reply: string;
  policy_code: string | null;
  verification: string;
  analysis: {
    intent: string;
    orders: string[];
    damaged: boolean;
    flagged: boolean;
  };
};
export type Report = {
  invoice_id: number;
  status: string;
  replayed: boolean;
  verified_supplier: boolean;
  ocr_pages: number[];
  receipt_numbers: string[];
  expected_total: string | null;
  expected_currency: string | null;
  document: {
    number: string;
    supplier: string;
    name: string;
    currency: string;
    total: string;
    subtotal: string;
    tax: string;
    po: string;
    issued: string;
    items: {
      sku: string;
      quantity: number;
      unit_price: string;
      amount: string;
    }[];
  };
  differences: {
    code: string;
    sku: string | null;
    expected: string;
    actual: string;
    variance: string | null;
  }[];
};
export type Run = {
  id: string;
  kind: "invoice" | "support";
  source_id: number;
  status: string;
  fingerprint: string;
  reason: string | null;
  action: string;
};
export type Review = {
  workflow: Run;
  proposal: Record<string, string | number>;
  current: boolean;
  executed: Record<string, string | number> | null;
  history: { status: string; actor: string; at: string }[];
};
export const names: Record<Page, string> = {
  overview: "Overview",
  support: "Smart inbox",
  invoice: "Invoices",
  approval: "Approval center",
  knowledge: "Knowledge base",
  audit: "Audit log",
};
export function pages(role: Role) {
  return (Object.keys(names) as Page[]).filter(
    (k) =>
      !(role === "finance" && ["support", "knowledge"].includes(k)) &&
      !(role === "support" && k === "invoice"),
  );
}
export function label(s?: string | null) {
  return s ? s.replaceAll("_", " ").replace(/^./, (a) => a.toUpperCase()) : "—";
}
export const stamp = (date?: string | null) =>
  date
    ? new Date(date).toLocaleString("en-US", {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "—";
export const amount = (value?: string | null, currency?: string | null) =>
  value
    ? [currency || "", value.replace(/\B(?=(\d{3})+(?!\d))/g, ",")]
        .join(" ")
        .trim()
    : "—";
export function query(kind: Kind, status = "", page = 1) {
  return (
    "/dashboard/records/" +
    kind +
    "?" +
    new URLSearchParams({ status, page: String(page) })
  );
}
export const statuses = [
  "pending",
  "approved",
  "completed",
  "rejected",
  "blocked",
];
export function relativeTitle(row: Row) {
  return (
    row.subject ||
    row.number ||
    (row.kind === "support" ? "Ticket" : "Invoice") +
      " #" +
      (row.source_id ?? row.id)
  );
}
