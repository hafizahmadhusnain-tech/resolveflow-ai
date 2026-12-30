import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutGrid,
  Inbox,
  Files,
  ShieldCheck,
  BookOpen,
  History,
  LogOut,
  PanelLeft,
  RefreshCw,
  Upload,
  MailPlus,
  ChevronRight,
  Layers,
  Search,
  Command,
  ArrowRight,
  FlaskConical,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";
import {
  type Page,
  type Row,
  type Summary,
  type Session,
  names,
  pages,
  label,
} from "./domain";
import { Brand, Feedback, Dialog } from "./ui";
import { Login } from "./login";
import { Overview } from "./overview";
import { Knowledge, Records } from "./records";
import { Detail, type Panel } from "./detail";
import { useData } from "./api";

const icons = {
  overview: LayoutGrid,
  support: Inbox,
  invoice: Files,
  approval: ShieldCheck,
  knowledge: BookOpen,
  audit: History,
};
const descriptions = {
  overview: "Track support, finance and workflow activity.",
  support: "Inspect customer tickets, intent and draft replies.",
  invoice: "Verify invoices against purchase orders and receipts.",
  approval: "Review proposals, decisions and approved actions.",
  knowledge: "Search the approved refund policies used in drafts.",
  audit: "Trace workflow events and review decisions.",
};
function Workspace({
  session,
  logout,
}: {
  session: Session;
  logout: () => void;
}) {
  const { user, token, config } = session;
  const nav = pages(user.role);
  const current = () =>
    nav.find((p) => p === location.hash.slice(1)) || "overview";
  const [page, setPage] = useState<Page>(current),
    [filter, setFilter] = useState(""),
    [menu, toggle] = useState(false),
    [compact, collapse] = useState(false);
  const [panel, show] = useState<Panel>(),
    [version, refresh] = useState(0),
    [days, range] = useState(7),
    [search, find] = useState<string>();
  const { data: summary, error } = useData<Summary>(
    "/dashboard/overview?days=" + days,
    token,
    version,
  );
  const showcase = config.mode === "showcase";
  const demo = config.mode === "demo";
  function navigate(next: Page, status = "") {
    if (location.hash !== "#" + next) history.pushState(null, "", "#" + next);
    setPage(next);
    setFilter(status);
    find(undefined);
    toggle(false);
    show(undefined);
  }
  useEffect(() => {
    function route() {
      const next = current();
      setPage(next);
      setFilter("");
      show(undefined);
      toggle(false);
    }
    function keys(e: KeyboardEvent) {
      if (
        (e.metaKey || e.ctrlKey) &&
        e.key.toLowerCase() === "k" &&
        !document.querySelector("dialog")
      ) {
        e.preventDefault();
        find("");
      }
      if (e.key === "Escape") toggle(false);
    }
    window.addEventListener("popstate", route);
    window.addEventListener("keydown", keys);
    return () => {
      window.removeEventListener("popstate", route);
      window.removeEventListener("keydown", keys);
    };
  }, []);
  useEffect(() => {
    document.title = names[page] + " · ResolveFlow";
    window.scrollTo(0, 0);
  }, [page]);
  function open(row: Row) {
    if (page === "invoice" || page === "support") show({ type: page, row });
    else show({ type: "workflow", id: String(row.id) });
  }
  const pending = summary?.counts.pending || 0;
  const shortcut = (key: Page) => {
    const Icon = icons[key];
    return (
      <button
        key={key}
        title={names[key]}
        aria-label={names[key]}
        aria-current={page === key ? "page" : undefined}
        onClick={() => navigate(key)}
      >
        <Icon />
        <span>{names[key]}</span>
        {key === "approval" && pending > 0 && <b>{pending}</b>}
      </button>
    );
  };
  return (
    <div
      className={"shell " + (compact ? "compact " : "") + (menu ? "menu" : "")}
    >
      {menu && (
        <button
          className="shade"
          aria-label="Close menu"
          onClick={() => toggle(false)}
        />
      )}
      <aside>
        <Brand />
        <div className="workspace">
          <div className="tile purple">
            <Layers />
          </div>
          <div>
            <strong>{demo || showcase ? "Demo workspace" : "Operations"}</strong>
            <small>{label(user.role)} access</small>
          </div>
        </div>
        <nav>
          <small>Workspace</small>
          {nav.slice(0, nav.indexOf("approval") + 1).map(shortcut)}
          <small>Resources</small>
          {nav.slice(nav.indexOf("approval") + 1).map(shortcut)}
        </nav>
        <div className="profile">
          <div className="avatar">{user.role.slice(0, 2).toUpperCase()}</div>
          <div>
            <strong>{label(user.role)}</strong>
            <small>{demo ? "Demo account" : user.id.slice(0, 8)}</small>
          </div>
          <button
            className="icon"
            title="Sign out"
            aria-label="Sign out"
            onClick={logout}
          >
            <LogOut />
          </button>
        </div>
      </aside>
      <main className="work">
        <div className="topbar">
          <button
            aria-label="Toggle navigation"
            className="icon"
            onClick={() =>
              window.innerWidth < 900 ? toggle(!menu) : collapse(!compact)
            }
          >
            <PanelLeft />
          </button>
          <span>Workspace</span>
          <ChevronRight />
          <strong>{names[page]}</strong>
          <div className="grow" />
          <button
            className="quick"
            aria-label="Find a page"
            onClick={() => find("")}
          >
            <Search />
            <span>Find a page</span>
            <kbd>
              <Command /> K
            </kbd>
          </button>
          {(demo || showcase) && (
            <div className="demo">
              <FlaskConical />
              {showcase ? "Read-only demo" : "Demo"}
            </div>
          )}
          <button
            aria-label="Refresh data"
            className="icon"
            title="Refresh data"
            onClick={() => refresh((n) => n + 1)}
          >
            <RefreshCw />
          </button>
        </div>
        <div className="content">
          <header className="pageHead">
            <div>
              <h1>{names[page]}</h1>
              <p>{descriptions[page]}</p>
            </div>
            <div className="flex gap-2 flex-wrap">
              {page === "overview" && (
                <button
                  className="primary"
                  onClick={() => navigate("approval", "pending")}
                >
                  <ShieldCheck />
                  Review queue{pending > 0 ? " (" + pending + ")" : ""}
                </button>
              )}
              {!showcase && page === "invoice" && (
                <button
                  className="primary"
                  onClick={() => show({ type: "upload" })}
                >
                  <Upload />
                  Upload invoice
                </button>
              )}
              {page === "support" && (demo || user.role === "admin") && (
                <button
                  className="primary"
                  onClick={() => show({ type: demo ? "sample" : "gmail" })}
                >
                  <MailPlus />
                  {demo ? "Import sample" : "Import Gmail"}
                </button>
              )}
            </div>
          </header>
          {page === "overview" ? (
            summary ? (
              <Overview
                summary={summary}
                token={token}
                refresh={version}
                days={days}
                setDays={range}
                navigate={navigate}
                open={open}
              />
            ) : (
              <Feedback error={error} />
            )
          ) : page === "knowledge" ? (
            <Knowledge token={token} refresh={version} />
          ) : (
            <Records
              key={page + filter}
              initial={filter}
              kind={page}
              token={token}
              refresh={version}
              open={open}
            />
          )}
          <div className="footnote">
            <ShieldCheck />
            Mock actions only · No emails or payments are sent
          </div>
        </div>
      </main>
      {panel && (
        <Detail
          key={version}
          panel={panel}
          session={session}
          close={() => show(undefined)}
          done={(next) => {
            refresh((n) => n + 1);
            show(next);
          }}
        />
      )}
      {search !== undefined && (
        <Dialog title="Find a page" close={() => find(undefined)}>
          <label className="search">
            <Search />
            <input
              aria-label="Search pages"
              placeholder="Type a page name"
              autoFocus
              value={search}
              onChange={(e) => find(e.target.value)}
            />
          </label>
          {nav
            .filter((p) =>
              names[p].toLowerCase().includes(search.toLowerCase()),
            )
            .map((p) => (
              <button className="recent" key={p} onClick={() => navigate(p)}>
                {names[p]}
                <ArrowRight />
              </button>
            ))}
          {!nav.some((p) =>
            names[p].toLowerCase().includes(search.toLowerCase()),
          ) && <Feedback empty="No matching pages" />}
        </Dialog>
      )}
    </div>
  );
}
function App() {
  const [session, enter] = useState<Session>(),
    [expired, expire] = useState(false);
  useEffect(() => {
    function end() {
      if (session) {
        enter(undefined);
        expire(true);
      }
    }
    window.addEventListener("session-expired", end);
    return () => window.removeEventListener("session-expired", end);
  }, [session]);
  return session ? (
    <Workspace
      session={session}
      logout={() => {
        enter(undefined);
        expire(false);
        location.hash = "";
      }}
    />
  ) : (
    <Login enter={enter} expired={expired} />
  );
}
createRoot(document.getElementById("root")!).render(<App />);
