import { useEffect, useState } from "react";
import { Badge, Card, ErrorBox, PageTitle, Spinner, StatCard, btnCls, btnGhostCls, inputCls, selectCls } from "../components/ui.jsx";
import { get, post } from "../api.js";

const FIELDS = [["all", "All fields"], ["title", "Title"], ["author", "Author"], ["abstract", "Abstract"]];
const LIMIT = 30;

function PreprocessPanel() {
  const [text, setText] = useState("Neural networks are learning better representations of Information Retrieval papers!");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(e) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    setError("");
    try {
      setResult(await post("/api/preprocess", { text }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const rows = result
    ? [
        ["Original", result.original],
        ["Normalized (lowercase)", result.normalized],
        ["Tokens", result.tokens.join("  ")],
        ["After stop-word removal", result.after_stopword_removal.join("  ")],
        ["Stemmed (Porter)", result.stemmed.join("  ")],
        ["Lemmatized (WordNet)", result.lemmatized.join("  ")],
        ["Final index terms", result.final_index_terms.join("  ")],
      ]
    : [];

  return (
    <Card title="Text preprocessing: original vs processed">
      <form onSubmit={run} className="space-y-3">
        <textarea className={inputCls} rows={3} value={text} onChange={(e) => setText(e.target.value)} />
        <button className={btnCls} type="submit" disabled={busy}>Process text</button>
      </form>
      <div className="mt-3"><ErrorBox message={error} /></div>
      {result && (
        <dl className="mt-4 divide-y divide-slate-100 text-sm">
          {rows.map(([label, value]) => (
            <div key={label} className="grid gap-1 py-2 sm:grid-cols-4">
              <dt className="font-medium text-slate-500">{label}</dt>
              <dd className="break-words font-mono text-xs text-slate-800 sm:col-span-3">{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </Card>
  );
}

export default function IndexExplorer() {
  const [stats, setStats] = useState(null);
  const [field, setField] = useState("all");
  const [prefix, setPrefix] = useState("");
  const [sort, setSort] = useState("df");
  const [offset, setOffset] = useState(0);
  const [terms, setTerms] = useState(null);
  const [selected, setSelected] = useState("");
  const [lookup, setLookup] = useState("");
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");
  const [rebuilding, setRebuilding] = useState(false);

  const loadStats = () => get("/api/index/stats").then(setStats).catch((e) => setError(e.message));

  useEffect(() => {
    loadStats();
  }, []);

  useEffect(() => {
    let cancelled = false;
    get("/api/index/terms", { field, prefix, sort, limit: LIMIT, offset })
      .then((d) => !cancelled && setTerms(d))
      .catch((e) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [field, prefix, sort, offset]);

  useEffect(() => {
    if (!selected) {
      setDetail(null);
      return undefined;
    }
    let cancelled = false;
    setError("");
    get("/api/index/term", { term: selected, field, limit: 50 })
      .then((d) => !cancelled && setDetail(d))
      .catch((e) => {
        if (!cancelled) {
          setError(e.message);
          setDetail(null);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [selected, field]);

  async function rebuild() {
    setRebuilding(true);
    try {
      setStats(await post("/api/index/rebuild", {}));
    } catch (e) {
      setError(e.message);
    } finally {
      setRebuilding(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageTitle title="Index Explorer" subtitle="Inspect the positional inverted index: dictionary, postings lists, term and document frequencies." />
      <ErrorBox message={error} />

      {stats && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <StatCard label="Documents" value={stats.total_documents} />
          <StatCard label="Unique terms" value={stats.unique_terms} />
          <StatCard label="Total tokens" value={stats.total_tokens} />
          <StatCard label="Postings entries" value={stats.postings_entries} />
        </div>
      )}
      <div className="flex items-center gap-3 text-xs text-slate-500">
        {stats && <span>Built in {stats.build_ms} ms</span>}
        <button className={btnGhostCls} onClick={rebuild} disabled={rebuilding}>
          {rebuilding ? "Rebuilding..." : "Rebuild index"}
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Dictionary (stemmed index terms)">
          <div className="mb-3 flex flex-wrap gap-2">
            <select className={selectCls} value={field} onChange={(e) => { setField(e.target.value); setOffset(0); }}>
              {FIELDS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
            <select className={selectCls} value={sort} onChange={(e) => { setSort(e.target.value); setOffset(0); }}>
              <option value="df">Sort by document frequency</option>
              <option value="alpha">Sort alphabetically</option>
            </select>
            <input className={`${inputCls} flex-1`} placeholder="Filter by prefix, e.g. retri" value={prefix} onChange={(e) => { setPrefix(e.target.value); setOffset(0); }} />
          </div>
          {!terms ? (
            <Spinner />
          ) : (
            <>
              <div className="max-h-96 overflow-y-auto rounded-lg border border-slate-100">
                <table className="w-full text-left text-sm">
                  <thead className="sticky top-0 bg-slate-50 text-xs uppercase text-slate-500">
                    <tr><th className="px-3 py-2">Term</th><th className="px-3">df</th><th className="px-3">cf</th></tr>
                  </thead>
                  <tbody>
                    {terms.items.map((t) => (
                      <tr key={t.term} onClick={() => setSelected(t.term)} className={`cursor-pointer border-t border-slate-100 hover:bg-blue-50 ${selected === t.term ? "bg-blue-50" : ""}`}>
                        <td className="px-3 py-1.5 font-mono">{t.term}</td>
                        <td className="px-3">{t.df}</td>
                        <td className="px-3">{t.cf}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
                <span>{terms.total.toLocaleString()} terms</span>
                <div className="flex gap-2">
                  <button className={btnGhostCls} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>Previous</button>
                  <button className={btnGhostCls} disabled={offset + LIMIT >= terms.total} onClick={() => setOffset(offset + LIMIT)}>Next</button>
                </div>
              </div>
            </>
          )}
        </Card>

        <Card title="Postings list">
          <form
            className="mb-3 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (lookup.trim()) setSelected(lookup.trim());
            }}
          >
            <input className={inputCls} placeholder="Look up any word, e.g. retrieval" value={lookup} onChange={(e) => setLookup(e.target.value)} />
            <button className={btnCls} type="submit">Look up</button>
          </form>
          {!detail && <p className="text-sm text-slate-500">Click a term or look one up to see its postings.</p>}
          {detail && (
            <div>
              <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
                <Badge>index term: {detail.term}</Badge>
                <Badge tone="slate">df = {detail.df}</Badge>
                <Badge tone="slate">cf = {detail.cf}</Badge>
              </div>
              {!detail.found ? (
                <p className="text-sm text-slate-500">This term does not occur in the selected field.</p>
              ) : (
                <div className="max-h-80 overflow-y-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="sticky top-0 bg-slate-50 text-xs uppercase text-slate-500">
                      <tr><th className="px-2 py-2">Document</th><th className="px-2">tf</th><th className="px-2">Positions</th></tr>
                    </thead>
                    <tbody>
                      {detail.postings.map((p) => (
                        <tr key={p.doc_id} className="border-t border-slate-100 align-top">
                          <td className="px-2 py-1.5">
                            <div className="font-mono text-xs text-slate-400">{p.arxiv_id}</div>
                            {p.title}
                          </td>
                          <td className="px-2">{p.tf}</td>
                          <td className="px-2 font-mono text-xs">{p.positions.join(", ")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {detail.df > detail.postings_shown && <p className="mt-2 text-xs text-slate-400">Showing {detail.postings_shown} of {detail.df} documents.</p>}
                </div>
              )}
            </div>
          )}
        </Card>
      </div>

      <PreprocessPanel />
    </div>
  );
}