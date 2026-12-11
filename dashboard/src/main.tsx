import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { ApiError, api, asObject, formatJson, time, usd, words } from "./api";
import type { Detail, Execution, Identity, QueueHealth, Stats, Workflow } from "./api";
import "./styles.css";

type View = "Workflows" | "Executions" | "Errors" | "Usage";
const views: View[] = ["Workflows", "Executions", "Errors", "Usage"];
const pageSize = 20;
const message = (error: unknown) => error instanceof Error ? error.message : String(error);

function App() {
  const [user, setUser] = useState<Identity>();
  const [checking, setChecking] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api<Identity>("/auth/me").then((identity) => {
      if (active) setUser(identity);
    }).catch((err: unknown) => {
      if (active && !(err instanceof ApiError && err.status === 401)) setError(message(err));
    }).finally(() => { if (active) setChecking(false); });
    return () => { active = false; };
  }, []);
  if (checking) return <main className="gate"><p role="status">Checking session…</p></main>;
  if (user) return <Console user={user} onSignOut={() => setUser(undefined)} />;
  return <Login connected={setUser} initialError={error} />;
}

function Login({ connected, initialError }: { connected: (identity: Identity) => void; initialError: string }) {
  const [error, setError] = useState(initialError);
  const [busy, setBusy] = useState(false);
  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setBusy(true); setError("");
    try {
      connected(await api<Identity>("/auth/session", {
        method: "POST", body: JSON.stringify(Object.fromEntries(fields)),
      }));
    } catch (err) { setError(message(err)); }
    finally { setBusy(false); }
  }
  return <main className="gate">
    <form className="login panel" onSubmit={signIn}>
      <span className="brand">Automation Forge</span>
      <h1>Sign in</h1>
      <label>Username<input name="username" autoComplete="username" required maxLength={64} /></label>
      <label>Password<input name="password" type="password" autoComplete="current-password" required maxLength={128} /></label>
      {error && <p role="alert" className="error">{error}</p>}
      <button disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
    </form>
  </main>;
}

function Console({ user, onSignOut }: { user: Identity; onSignOut: () => void }) {
  const [view, setView] = useState<View>("Workflows");
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [stats, setStats] = useState<Stats>();
  const [queue, setQueue] = useState<QueueHealth>();
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const report = useCallback((err: unknown) => {
    if (err instanceof ApiError && err.status === 401) onSignOut();
    else setError(message(err));
  }, [onSignOut]);
  const refresh = () => { setError(""); setRevision((current) => current + 1); };
  useEffect(() => {
    let active = true;
    Promise.all([api<Workflow[]>("/workflows"), api<Stats>("/stats"), api<QueueHealth>("/ops/queue")])
      .then(([templates, totals, health]) => {
        if (active) { setWorkflows(templates); setStats(totals); setQueue(health); }
      })
      .catch((err: unknown) => { if (active) report(err); });
    return () => { active = false; };
  }, [revision, report]);
  const workflow = workflows.find((item) => item.slug === selected) ?? workflows[0];
  const canRun = user.role !== "viewer";
  const succeeded = stats?.counts.succeeded ?? 0;
  const failed = stats?.counts.failed ?? 0;
  const count = Object.values(stats?.counts ?? {}).reduce((sum, number) => sum + number, 0);
  return <>
    <header className="top">
      <div className="top-inner">
        <span className="brand">Automation Forge</span>
        <nav aria-label="Administration">{views.map((item) =>
          <button className="nav" aria-current={view === item ? "page" : undefined} key={item}
            onClick={() => { setError(""); setView(item); }}>{item}</button>)}</nav>
        <div className="account">
          <span>{user.username} <small>{user.role}</small></span>
          <button className="quiet" onClick={() => api<void>("/auth/session", { method: "DELETE" })
            .then(onSignOut).catch(report)}>Sign out</button>
        </div>
      </div>
    </header>
    <main className="shell">
      <div className="heading"><h1>{view}</h1><button className="quiet" onClick={refresh}>Refresh</button></div>
      {error && <p role="alert" className="error">{error}</p>}
      {queue?.alert && <p role="alert" className="error">
        Queue delayed. {queue.ready} ready, oldest waiting {queue.oldest_ready_seconds}s,
        {" "}{queue.expired_leases} expired leases.
      </p>}
      {view === "Workflows" && <>
        <dl className="stats">
          <div><dt>Total executions</dt><dd>{stats ? count : "—"}</dd></div>
          <div><dt>Succeeded</dt><dd>{stats ? succeeded : "—"}</dd></div>
          <div><dt>Failed</dt><dd>{stats ? failed : "—"}</dd></div>
          <div><dt>Success rate</dt><dd>{succeeded + failed ? `${Math.round(succeeded / (succeeded + failed) * 100)}%` : "—"}</dd></div>
        </dl>
        {workflow ? <div className="workspace">
          <aside className="panel templates" aria-label="Workflow templates">
            {workflows.map((item) => <button key={item.slug} aria-pressed={workflow.slug === item.slug}
              onClick={() => setSelected(item.slug)}>{item.title}</button>)}
          </aside>
          <WorkflowEditor key={workflow.slug} workflow={workflow} canRun={canRun}
            admin={user.role === "admin"} report={report} onSubmit={() => { refresh(); setView("Executions"); }}
            onSave={refresh} />
        </div> : <p role="status">{error ? "Workflows unavailable." : "Loading workflows…"}</p>}
      </>}
      {(view === "Executions" || view === "Errors") && <History key={view} errors={view === "Errors"}
        canRun={canRun} admin={user.role === "admin"} revision={revision} report={report} refresh={refresh} />}
      {view === "Usage" && <Usage stats={stats} />}
    </main>
  </>;
}

function WorkflowEditor({ workflow, canRun, admin, report, onSubmit, onSave }: {
  workflow: Workflow; canRun: boolean; admin: boolean; report: (err: unknown) => void;
  onSubmit: () => void; onSave: () => void;
}) {
  const [payload, setPayload] = useState(() => formatJson(workflow.example));
  const [options, setOptions] = useState(() => formatJson(workflow.options));
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  async function loadFile(file: File) {
    setNotice("");
    try {
      const name = file.name.toLowerCase();
      if (name.endsWith(".csv") && workflow.slug === "report") {
        if (file.size > 1_000_000) throw new Error("CSV files must be 1 MB or smaller.");
        const csv = await file.text();
        setPayload(formatJson({ format: "csv", csv_text: csv }));
      } else {
        if (file.size > 2_100_000) throw new Error("PDF and XLSX files must be 2.1 MB or smaller.");
        const bytes = new Uint8Array(await file.arrayBuffer());
        const parts = [];
        for (let start = 0; start < bytes.byteLength; start += 8192) {
          parts.push(String.fromCharCode(...bytes.subarray(start, start + 8192)));
        }
        const content = btoa(parts.join(""));
        if (workflow.slug === "invoice") {
          setPayload(formatJson({ pdf_base64: content }));
        } else {
          setPayload(formatJson({ format: "xlsx", xlsx_base64: content }));
        }
      }
    } catch (err) { report(err); }
  }
  async function action(save: boolean) {
    setBusy(true); setNotice("");
    try {
      const parsed = asObject(options);
      if (save) {
        await api(`/workflows/${workflow.slug}/config`, { method: "PUT", body: JSON.stringify({ options: parsed }) });
        setNotice("Configuration saved.");
        onSave();
      } else {
        await api(`/workflows/${workflow.slug}/executions`, {
          method: "POST", body: JSON.stringify({ input: asObject(payload), options: parsed, idempotency_key: crypto.randomUUID() }),
        });
        onSubmit();
      }
    } catch (err) { report(err); }
    finally { setBusy(false); }
  }
  return <section className="panel editor">
    <h2>{workflow.title}</h2>
    <label>Configuration JSON<textarea spellCheck={false} value={options}
      readOnly={!canRun} onChange={(event) => setOptions(event.target.value)} /></label>
    <details><summary>Configuration schema</summary><pre>{formatJson(workflow.config_schema)}</pre></details>
    {canRun && (workflow.slug === "invoice" || workflow.slug === "report") && <label className="file-input">
      {workflow.slug === "invoice" ? "Load a PDF" : "Load a CSV or Excel file"}
      <input type="file" accept={workflow.slug === "invoice" ? ".pdf" : ".csv,.xlsx"}
        onChange={(event) => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (file) void loadFile(file);
        }} />
    </label>}
    <label>Execution input JSON<textarea spellCheck={false} value={payload}
      readOnly={!canRun} onChange={(event) => setPayload(event.target.value)} /></label>
    <details><summary>Input schema</summary><pre>{formatJson(workflow.input_schema)}</pre></details>
    <div className="actions">
      {canRun && <button disabled={busy} onClick={() => void action(false)}>Run workflow</button>}
      {admin && <button disabled={busy} className="quiet" onClick={() => void action(true)}>Save defaults</button>}
      {canRun && <button className="quiet" onClick={() => { setPayload(formatJson(workflow.example)); setOptions(formatJson(workflow.options)); }}>Reset input and options</button>}
    </div>
    {notice && <p role="status">{notice}</p>}
  </section>;
}

function History({ errors, canRun, admin, revision, report, refresh }: {
  errors: boolean; canRun: boolean; admin: boolean; revision: number;
  report: (err: unknown) => void; refresh: () => void;
}) {
  const [rows, setRows] = useState<Execution[]>();
  const [detail, setDetail] = useState<Detail>();
  const [offset, setOffset] = useState(0);
  const [filter, setFilter] = useState("");
  const [approved, setApproved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [detailId, setDetailId] = useState("");
  useEffect(() => {
    let active = true;
    const path = errors ? "/errors" : `/executions?limit=${pageSize}&offset=${offset}&state=${encodeURIComponent(filter)}`;
    api<Execution[]>(path).then((next) => { if (active) setRows(next); })
      .catch((err: unknown) => { if (active) report(err); });
    return () => { active = false; };
  }, [errors, filter, offset, revision, report]);
  useEffect(() => {
    if (!detailId) return;
    let active = true;
    api<Detail>(`/executions/${detailId}`).then((item) => { if (active) setDetail(item); })
      .catch((err: unknown) => { if (active) report(err); });
    return () => { active = false; };
  }, [detailId, revision, report]);
  async function approve(id: string) {
    setBusy(true);
    try {
      await api(`/executions/${id}/approval`, { method: "POST", body: JSON.stringify({ confirm: true }) });
      setApproved(false);
      refresh();
    } catch (err) { report(err); }
    finally { setBusy(false); }
  }
  return <>
    {!errors && <label className="filter">Status<select value={filter} onChange={(event) => {
      setOffset(0); setRows(undefined); setFilter(event.target.value);
    }}>
      <option value="">All statuses</option>
      {["awaiting_approval", "queued", "running", "succeeded", "failed"].map((value) =>
        <option key={value} value={value}>{words(value)}</option>)}
    </select></label>}
    <div className="panel table-wrap">
      <table><thead><tr><th>Workflow</th><th>Status</th><th>Requested</th>
        <th>{errors ? "Error" : "Attempts"}</th>{canRun && <th>Details</th>}</tr></thead>
        <tbody>{rows?.map((row) => <tr key={row.id}>
          <td>{row.workflow}</td><td><span className={`status ${row.status}`}>{words(row.status)}</span></td>
          <td>{time(row.created_at)} <small>{row.requested_by}</small></td>
          <td>{errors ? row.error : row.attempts}</td>
          {canRun && <td><button className="quiet" onClick={() => {
            if (detailId !== row.id) { setApproved(false); setDetail(undefined); setDetailId(row.id); }
          }}>View <span className="sr-only">{row.workflow} execution {row.id}</span></button></td>}
        </tr>)}</tbody>
      </table>
      {!rows?.length && <p className="empty" role="status">{rows ? "No matching executions." : "Loading executions…"}</p>}
    </div>
    {!errors && <div className="actions pagination">
      <button className="quiet" disabled={!offset} onClick={() => { setRows(undefined); setOffset(offset - pageSize); }}>Previous</button>
      <span>Page {offset / pageSize + 1}</span>
      <button className="quiet" disabled={rows?.length !== pageSize} onClick={() => { setRows(undefined); setOffset(offset + pageSize); }}>Next</button>
    </div>}
    {detail && <section className="panel editor detail">
      <div className="heading"><h2>Execution details</h2><button className="quiet" onClick={() => {
        setDetail(undefined); setDetailId("");
      }}>Close details</button></div>
      <p><code>{detail.id}</code> · {words(detail.status)} · {usd(detail.estimated_cost_usd)}</p>
      {detail.error && <p className="error" role="alert">{detail.error_code}: {detail.error}</p>}
      {detail.approval && <p>{detail.approval.kind} destination <code>{detail.approval.destination}</code>
        {detail.approval.model && ` · ${detail.approval.model}`}
        {detail.approved_by && ` · Approved by ${detail.approved_by} on ${time(detail.approved_at)}`}</p>}
      {detail.redacted_at && <p role="status">Execution data redacted on {time(detail.redacted_at)}.</p>}
      <details open><summary>Input</summary><pre>{formatJson(detail.payload)}</pre></details>
      <details><summary>Configuration snapshot</summary><pre>{formatJson(detail.options)}</pre></details>
      <details open><summary>Result</summary><pre>{detail.result ? formatJson(detail.result) : "No result recorded."}</pre></details>
      {detail.result && <button className="quiet" onClick={() => {
        const url = URL.createObjectURL(new Blob([formatJson(detail.result)], { type: "application/json" }));
        const link = document.createElement("a");
        link.href = url; link.download = `${detail.workflow}-${detail.id}.json`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }}>Download result JSON</button>}
      {admin && detail.status === "awaiting_approval" && <div className="approval">
        <label><input type="checkbox" checked={approved} onChange={(event) => setApproved(event.target.checked)} />
          I reviewed the input and authorize this execution to send data to the displayed destination.</label>
        <button disabled={!approved || busy} onClick={() => void approve(detail.id)}>Approve execution</button>
      </div>}
    </section>}
  </>;
}

function Usage({ stats }: { stats?: Stats }) {
  const total = stats?.usage.reduce((sum, item) => sum + item.estimated_cost_usd, 0) ?? 0;
  return <section className="panel table-wrap">
    <div className="table-title"><h2>LLM usage</h2><span>Estimated total {usd(total)}</span></div>
    <table><thead><tr><th>Provider</th><th>Input tokens</th><th>Output tokens</th><th>Estimated cost</th></tr></thead>
      <tbody>{stats?.usage.map((item) => <tr key={item.provider}>
        <td>{item.provider}</td><td>{item.input_tokens.toLocaleString()}</td>
        <td>{item.output_tokens.toLocaleString()}</td><td>{usd(item.estimated_cost_usd)}</td>
      </tr>)}</tbody></table>
    {!stats?.usage.length && <p className="empty" role="status">{stats ? "No provider usage recorded." : "Loading usage…"}</p>}
  </section>;
}

createRoot(document.getElementById("root")!).render(<App />);
