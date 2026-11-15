import { useCallback, useEffect, useState } from "react";
import { Card, ErrorBox, PageTitle, StatCard, btnCls, inputCls, selectCls } from "../components/ui.jsx";
import { get, post } from "../api.js";

export default function Crawler() {
  const [categories, setCategories] = useState([]);
  const [category, setCategory] = useState("all");
  const [count, setCount] = useState(200);
  const [primaryOnly, setPrimaryOnly] = useState(true);
  const [status, setStatus] = useState(null);
  const [stats, setStats] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [s, st] = await Promise.all([get("/api/collect/status"), get("/api/stats/papers")]);
      setStatus(s);
      setStats(st);
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    get("/api/categories").then(setCategories).catch(() => setCategories([]));
    refresh();
  }, [refresh]);

  useEffect(() => {
    if (!status || !status.running) return undefined;
    const timer = setInterval(refresh, 2500);
    return () => clearInterval(timer);
  }, [status && status.running, refresh]);

  async function start(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await post("/api/collect", { category, count: Number(count), primary_only: primaryOnly });
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const running = status && status.running;

  return (
    <div className="space-y-6">
      <PageTitle title="Crawler Dashboard" subtitle="Collect paper metadata from the arXiv API (one request every 3 seconds, as arXiv requires)." />
      <ErrorBox message={error} />

      {stats && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <StatCard label="Total papers" value={stats.total_papers} />
          {Object.entries(stats.by_primary_category).slice(0, 3).map(([cat, n]) => (
            <StatCard key={cat} label={cat} value={n} />
          ))}
        </div>
      )}

      <Card title="Start a collection">
        <form onSubmit={start} className="flex flex-wrap items-end gap-3 text-sm">
          <div>
            <label className="mb-1 block text-slate-500">Category</label>
            <select className={selectCls} value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="all">All 5 categories</option>
              {categories.map((c) => <option key={c.code} value={c.code}>{c.code} - {c.name}</option>)}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-slate-500">Papers per category</label>
            <input type="number" min="1" max="1000" className={`${inputCls} w-32`} value={count} onChange={(e) => setCount(e.target.value)} />
          </div>
          <label className="flex items-center gap-2 pb-2 text-slate-600">
            <input type="checkbox" checked={primaryOnly} onChange={(e) => setPrimaryOnly(e.target.checked)} />
            Primary category only
          </label>
          <button className={btnCls} type="submit" disabled={busy || running}>{running ? "Collection running..." : "Start collection"}</button>
        </form>
        <p className="mt-3 text-xs text-slate-500">The search index is rebuilt automatically when a collection finishes. Papers already stored are never duplicated.</p>
      </Card>

      {status && (status.running || status.log.length > 0) && (
        <Card title={running ? "Progress (live)" : "Last run"}>
          {status.error && <ErrorBox message={status.error} />}
          <pre className="max-h-64 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">{status.log.join("\n")}</pre>
          {status.results.length > 0 && (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500">
                  <tr><th className="py-2">Category</th><th>Stored</th><th>New</th><th>Duplicates</th><th>Non-primary skipped</th><th>Scanned</th></tr>
                </thead>
                <tbody>
                  {status.results.map((r) => (
                    <tr key={r.category} className="border-t border-slate-100">
                      <td className="py-1.5 font-mono">{r.category}</td>
                      <td>{r.stored_total}</td>
                      <td>{r.added_this_run}</td>
                      <td>{r.skipped_duplicates}</td>
                      <td>{r.skipped_non_primary}</td>
                      <td>{r.scanned}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}