import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Inbox,
  BookOpen,
  ChartNoAxesCombined,
  MessagesSquare,
  Search,
  Check,
  Send,
  Package,
  ShieldCheck,
  Sparkles,
  Layers,
  Plus,
  ArrowLeft,
  PanelRight,
  UserRound,
  ArrowUpRight,
  Activity,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";

type Ticket = {
  id: number;
  version: number;
  name: string;
  status: string;
  subject: string;
  proposal?: number;
  details?: {
    id: number;
    item: string;
    cents: number;
    shipping: string;
    action: string;
  };
  messages: { role: string; body: string; at: number; source?: string }[];
  events: { label: string; at: number }[];
};
type Data = {
  tickets: Ticket[];
  docs: { title: string; chunks: number; vectors: number }[];
  provider: string;
};
const money = (n: number) => "$" + (n / 100).toFixed(2);
const clock = (at: number) =>
  new Date(at * 1000).toLocaleTimeString("en-US", {
    hour: "numeric",
    minute: "2-digit",
  });
function avatar(name: string) {
  return (
    <span
      className="avatar"
      style={{
        background: ["#e1dcff", "#fbe3ce", "#cdf1eb", "#d7e7ff", "#f9dcea"][
          name.charCodeAt(0) % 5
        ],
      }}
    >
      {name
        .split(" ")
        .map((x) => x[0])
        .join("")}
    </span>
  );
}
const badge = (t: Ticket) => (
  <span className={"badge " + t.status}>
    {t.status === "Approval"
      ? "Needs approval"
      : t.status === "Human"
        ? "Specialist"
        : t.status}
  </span>
);
function App() {
  const [data, set] = useState<Data>({ tickets: [], docs: [], provider: "" }),
    [page, go] = useState("Inbox"),
    [id, select] = useState(0),
    [chat, open] = useState(0),
    [filter, tab] = useState("All"),
    [query, search] = useState(""),
    [draft, write] = useState(""),
    [busy, wait] = useState(false),
    [error, warn] = useState(""),
    [mobile, show] = useState("list");
  const end = useRef<HTMLDivElement>(null);
  const { tickets, docs } = data;
  const list = tickets.filter(
    (t) =>
      (filter === "All" || filter === t.status) &&
      [t.name, t.subject, t.details?.id]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  const customer = page === "Test chat";
  const t = customer
    ? tickets.find((x) => x.id === chat)
    : list.find((x) => x.id === id) || list[0];
  const order = t?.details;
  async function refresh() {
    const r = await fetch("/api");
    if (!r.ok) throw Error("Cannot load inbox");
    set(await r.json());
  }
  useEffect(() => {
    refresh().catch((e) => warn(e.message));
    const timer = setInterval(() => refresh().catch(() => {}), 10000);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView();
    write("");
  }, [page, t?.id]);
  useEffect(() => {
    end.current?.scrollIntoView();
  }, [t?.messages.length]);
  async function act(action: string, text = "", cents?: number, file?: File) {
    if (busy) return;
    wait(true);
    warn("");
    try {
      const form = new FormData();
      if (file) form.append("file", file);
      const r = await fetch(file ? "/api/docs" : "/api/action", {
        method: "POST",
        headers: {
          "X-SupportFlow": "1",
          ...(!file ? { "Content-Type": "application/json" } : {}),
        },
        body: file
          ? form
          : JSON.stringify({
              id: t?.id,
              version: t?.version,
              key: crypto.randomUUID(),
              action,
              text,
              cents,
            }),
      });
      const res = await r.json();
      if (!r.ok)
        throw Error(
          typeof res.detail === "string" ? res.detail : "Check your input",
        );
      if (customer) open(res.id);
      write("");
      await refresh();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  const nav = ["Inbox", "Test chat", "Knowledge", "Analytics"];
  const approvals = tickets.filter((x) => x.status === "Approval").length;
  return (
    <main className={mobile}>
      <nav>
        <div className="brand">
          <Layers size={26} />
        </div>
        {[Inbox, MessagesSquare, BookOpen, ChartNoAxesCombined].map(
          (Icon, i) => (
            <button
              key={i}
              title={nav[i]}
              aria-label={nav[i]}
              disabled={busy}
              className={page === nav[i] ? "active" : ""}
              onClick={() => {
                go(nav[i]);
                show("list");
                warn("");
              }}
            >
              <Icon size={21} />
            </button>
          ),
        )}
        <span className="grow" />
        <div className="me">GL</div>
      </nav>
      {error && (
        <button className="error" onClick={() => warn("")}>
          {error} ×
        </button>
      )}
      {page === "Inbox" && (
        <aside>
          <header>
            <h2>Inbox</h2>
            <span className="grow" />
            <button
              title="New test chat"
              onClick={() => {
                open(0);
                go("Test chat");
              }}
            >
              <Plus />
            </button>
          </header>
          <label className="search">
            <Search size={17} />
            <input
              placeholder="Search conversations"
              value={query}
              onChange={(e) => search(e.target.value)}
            />
          </label>
          <div className="tabs">
            {["All", "Approval", "Human", "Resolved"].map((f) => (
              <button
                key={f}
                className={filter === f ? "on" : ""}
                onClick={() => tab(f)}
              >
                {f === "Approval" ? "Review " + approvals : f}
              </button>
            ))}
          </div>
          <div className="scroll">
            {list.map((x) => (
              <button
                className={"row " + (t === x ? "selected" : "")}
                key={x.id}
                onClick={() => {
                  select(x.id);
                  show("detail");
                }}
              >
                {avatar(x.name)}
                <div className="grow">
                  <div className="line">
                    <b>{x.name}</b>
                    <small>{clock(x.messages.at(-1)!.at)}</small>
                  </div>
                  <p>{x.subject}</p>
                  {badge(x)}
                </div>
              </button>
            ))}
            {!list.length && <p>No matches</p>}
          </div>
        </aside>
      )}
      {(customer || page === "Inbox") && (
        <section className={customer ? "customer" : ""}>
          <header>
            {customer ? (
              <>
                <h2>Test chat</h2>
                <button disabled={busy} onClick={() => open(0)}>
                  <Plus />
                  New chat
                </button>
              </>
            ) : t ? (
              <>
                <button className="mobile" onClick={() => show("list")}>
                  <ArrowLeft />
                </button>
                <div>
                  <b>{t.name}</b>
                  <small className="block">Conversation #{1000 + t.id}</small>
                </div>
                <span className="grow" />
                {badge(t)}
                {!t.proposal && (
                  <button
                    className="outline"
                    onClick={() =>
                      act(t.status === "Human" ? "resolve" : "take")
                    }
                  >
                    {t.status === "Human" ? <Check /> : <UserRound />}
                    {t.status === "Human" ? "Resolve" : "Take over"}
                  </button>
                )}
                <button
                  className="toggle"
                  onClick={() => show(mobile === "info" ? "detail" : "info")}
                >
                  <PanelRight />
                </button>
              </>
            ) : null}
          </header>
          <div className="scroll thread">
            {customer && (
              <article>
                <h2>Shop as Maya Chen</h2>
                <p>Local store · No real payments or emails</p>
                {!t &&
                  [
                    "My bag #10482 arrived damaged. I want a full refund.",
                    "Where is order #10502?",
                    "Can I return order #10501?",
                    "How should I wash my linen shirt?",
                  ].map((q) => (
                    <button
                      className="prompt"
                      key={q}
                      disabled={busy}
                      onClick={() => act("chat", q)}
                    >
                      {q}
                      <ArrowUpRight />
                    </button>
                  ))}
              </article>
            )}
            {t && (
              <>
                <div className="date">
                  {new Date(t.messages[0].at * 1000).toLocaleDateString(
                    "en-US",
                    { month: "long", day: "numeric", year: "numeric" },
                  )}
                </div>
                {t.messages.map((m, i) => (
                  <div
                    key={i}
                    className={"msg " + (m.role === "Customer" ? "" : "answer")}
                  >
                    {m.role === "Customer" ? (
                      avatar(t.name)
                    ) : (
                      <span className="bot">
                        {m.role === "Specialist" ? <UserRound /> : <Sparkles />}
                      </span>
                    )}
                    <div>
                      <div className="by">
                        <b>{m.role === "Customer" ? t.name : m.role}</b>
                        {m.role === "SupportFlow" && <em>AI</em>}
                        <small>{clock(m.at)}</small>
                      </div>
                      <div className="bubble">
                        {m.body}
                        {m.source && (
                          <small className="block">Source · {m.source}</small>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
                {!customer && t.proposal && (
                  <form
                    className="approval"
                    key={t.id}
                    onSubmit={(e) => {
                      e.preventDefault();
                      act(
                        "approve",
                        "",
                        Math.round(
                          Number(new FormData(e.currentTarget).get("amount")) *
                            100,
                        ),
                      );
                    }}
                  >
                    <strong>
                      <ShieldCheck />
                      Refund approval required
                    </strong>
                    <p>
                      Order #{order?.id} exceeds the $200 automatic refund
                      limit.
                    </p>
                    <div className="line">
                      <label>
                        ${" "}
                        <input
                          aria-label="Refund amount"
                          name="amount"
                          type="number"
                          required
                          min=".01"
                          max={t.proposal / 100}
                          step=".01"
                          defaultValue={(t.proposal / 100).toFixed(2)}
                        />
                      </label>
                      <span className="grow" />
                      <button
                        type="button"
                        className="outline"
                        disabled={busy}
                        onClick={() => act("reject")}
                      >
                        Decline
                      </button>
                      <button className="primary" disabled={busy}>
                        <Check />
                        Approve
                      </button>
                    </div>
                  </form>
                )}
              </>
            )}
            {busy && <p>Processing…</p>}
            <div ref={end} />
          </div>
          {(customer || t) && (
            <form
              className="compose"
              onSubmit={(e) => {
                e.preventDefault();
                act(customer ? "chat" : "reply", draft);
              }}
            >
              <textarea
                maxLength={2000}
                disabled={!customer && !!t?.proposal}
                placeholder={
                  customer
                    ? "Ask about your order…"
                    : t?.proposal
                      ? "Review the refund before replying"
                      : "Reply as a specialist…"
                }
                value={draft}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    e.currentTarget.form?.requestSubmit();
                  }
                }}
                onChange={(e) => write(e.target.value)}
              />
              <button className="primary" disabled={!draft.trim() || busy}>
                <Send />
                Send
              </button>
            </form>
          )}
        </section>
      )}
      {page === "Inbox" && t && (
        <aside className="context">
          <header>
            <b>Customer details</b>
            <button className="toggle" onClick={() => show("detail")}>
              <ArrowLeft />
            </button>
          </header>
          <div className="scroll">
            <article>
              <div className="identity">
                {avatar(t.name)}
                <div>
                  <b>{t.name}</b>
                  <small className="block">
                    {t.name
                      .toLowerCase()

                      .replace(" ", ".")}
                    @example.com
                  </small>
                </div>
              </div>
            </article>
            <article>
              <strong>
                <Package />
                Order details
              </strong>
              {order ? (
                <>
                  <div className="order">
                    <div className="line">
                      <b>#{order.id}</b>
                      <b>{money(order.cents)}</b>
                    </div>
                    <p>{order.item}</p>
                    <small>{order.shipping}</small>
                    {order.action && <p>{order.action}</p>}
                  </div>
                </>
              ) : (
                <p>No linked order</p>
              )}
            </article>
            <article>
              <strong>
                <Activity />
                Activity
              </strong>
              {t.events.map((e, i) => (
                <div className="event" key={i}>
                  {e.label}
                  <small className="block">{clock(e.at)}</small>
                </div>
              ))}
            </article>
          </div>
        </aside>
      )}
      {page === "Knowledge" && (
        <section>
          <header>
            <h2>Knowledge base</h2>
            <label className="primary">
              <Plus />
              Upload
              <input
                hidden
                type="file"
                accept=".pdf,.md"
                disabled={busy}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) act("upload", "", 0, f);
                  e.target.value = "";
                }}
              />
            </label>
          </header>
          <article className="scroll">
            Upload public-facing policies as PDF or Markdown. Upload the same
            filename to replace it. {busy && "Indexing…"}
            {docs.map((d) => (
              <div key={d.title} className="prompt">
                <BookOpen />
                {d.title}
                <span className="grow" />
                {d.vectors}/{d.chunks} indexed
              </div>
            ))}
          </article>
        </section>
      )}
      {page === "Analytics" && (
        <section>
          <header>
            <h2>Analytics</h2>
          </header>
          <article>
            Local store · Includes seeded conversations · Routing via{" "}
            {data.provider}
            <div className="grid">
              {Object.entries({
                Conversations: tickets.length,
                "Automated resolutions": tickets.filter(
                  (x) =>
                    x.status === "Resolved" &&
                    x.messages.at(-1)?.role === "SupportFlow" &&
                    !x.events.some((e) => e.label.startsWith("Specialist")),
                ).length,
                "Pending approvals": approvals,
                "With a specialist": tickets.filter((x) => x.status === "Human")
                  .length,
              }).map(([k, v]) => (
                <div className="order" key={k}>
                  {k}
                  <h2>{v}</h2>
                </div>
              ))}
            </div>
          </article>
        </section>
      )}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
