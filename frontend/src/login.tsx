import { useState, type FormEvent } from "react";
import { ArrowRight, LockKeyhole, ShieldCheck } from "lucide-react";
import { type Config, type Session, type User } from "./domain";
import { request, useData } from "./api";
import { Brand, Feedback } from "./ui";
export function Login({
  enter,
  expired,
}: {
  enter: (value: Session) => void;
  expired: boolean;
}) {
  const { data: cfg, error } = useData<Config>("/dashboard/config", "");
  const [message, setMessage] = useState(
    expired ? "Session expired. Please sign in again." : "",
  );
  const [busy, setBusy] = useState(false);
  const [manual, setManual] = useState(false);
  const password =
    cfg?.mode === "supabase" && cfg.publishable && cfg.origin && !manual;
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!cfg || busy) return;
    const fields = new FormData(e.currentTarget);
    setBusy(true);
    setMessage("");
    try {
      let token = String(fields.get("secret"));
      if (password) {
        const response = await fetch(
          new URL("/auth/v1/token?grant_type=password", cfg.origin!),
          {
            method: "POST",
            redirect: "error",
            headers: {
              apikey: cfg.publishable!,
              "Content-Type": "application/json",
            },
            body: JSON.stringify({
              email: fields.get("email"),
              password: token,
            }),
            signal: AbortSignal.timeout(12000),
          },
        );
        if (!response.ok)
          throw new Error("Sign-in failed. Check your email and password.");
        token = (await response.json()).access_token;
      }
      const user = await request<User>("/me", token);
      enter({ user, token, config: cfg });
    } catch (err) {
      setMessage((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login">
      <section className="pitch">
        <Brand />
        <div className="art" aria-hidden>
          {Array.from({ length: 24 }, (_, i) => (
            <i
              key={i}
              style={{
                transform:
                  "rotate(" + (i * 5 - 40) + "deg) translateX(" + i * 3 + "px)",
              }}
            />
          ))}
        </div>
        <div>
          <div className="eyebrow">Operations workspace</div>
          <h1>
            Support and finance,
            <br />
            in one flow.
          </h1>
          <p>
            Track customer requests, verify invoices and review every automated
            action.
          </p>
        </div>
      </section>
      <section className="entry">
        <form onSubmit={login}>
          <div className="lg:hidden mb-12">
            <Brand />
          </div>
          <div className="tile purple">
            <LockKeyhole />
          </div>
          <h1>{cfg?.mode === "showcase" ? "ResolveFlow demo" : "Welcome back"}</h1>
          {cfg?.mode !== "showcase" && <p>Sign in to your ResolveFlow workspace.</p>}
          {!cfg ? (
            <>
              <Feedback error={error} />
              {error && (
                <button type="button" onClick={() => location.reload()}>
                  Retry
                </button>
              )}
            </>
          ) : cfg.mode === "showcase" ? (
            <>
              <p>Explore synthetic support and invoice workflows in read-only mode.</p>
              <button type="button" className="primary w-full" onClick={() =>
                enter({ config: cfg, token: "", user: { id: "visitor", role: "viewer" } })
              }>Explore demo <ArrowRight /></button>
            </>
          ) : (
            <>
              {password && (
                <label>
                  Email address
                  <input
                    name="email"
                    type="email"
                    autoComplete="username"
                    required
                  />
                </label>
              )}
              <label>
                {password
                  ? "Password"
                  : cfg.mode === "demo"
                    ? "Demo access token"
                    : "Supabase access token"}
                <input
                  key={password ? "password" : "token"}
                  type="password"
                  autoComplete={password ? "current-password" : "off"}
                  name="secret"
                  required
                  placeholder={
                    password ? "Enter your password" : "Paste your access token"
                  }
                />
              </label>
              {message && (
                <p className="error" role="alert">
                  {message}
                </p>
              )}
              <button className="primary w-full" disabled={busy}>
                {busy ? "Signing in…" : "Sign in"}
                <ArrowRight />
              </button>
              {cfg.publishable && (
                <button
                  type="button"
                  className="link w-full"
                  disabled={busy}
                  onClick={() => {
                    setMessage("");
                    setManual(!manual);
                  }}
                >
                  Use {manual ? "email and password" : "access token"}
                </button>
              )}
              <small>
                <ShieldCheck />
                {cfg.mode === "demo"
                  ? "Demo workspace · Synthetic data only"
                  : "Role-based access · Supabase Auth"}
              </small>
            </>
          )}
        </form>
      </section>
    </main>
  );
}
