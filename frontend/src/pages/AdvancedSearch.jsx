import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import PaperCard from "../components/PaperCard.jsx";
import { Badge, Card, ErrorBox, PageTitle, Pagination, Spinner, btnCls, inputCls, selectCls } from "../components/ui.jsx";
import { get } from "../api.js";

const MODES = [
  ["ranked", "Ranked (supports AND / OR / NOT, quotes, wildcards, field:)"],
  ["boolean", "Boolean (unranked set retrieval)"],
  ["synonyms", "Synonym expansion"],
  ["fuzzy", "Fuzzy matching (typo tolerant)"],
];
const FIELDS = [["all", "All fields"], ["title", "Title"], ["author", "Author"], ["abstract", "Abstract"]];
const ALGOS = [["bm25", "BM25"], ["tfidf", "TF-IDF"], ["cosine", "Cosine"]];

function SearchTab({ initialQ }) {
  const [form, setForm] = useState({ q: initialQ, mode: "ranked", field: "all", algorithm: "bm25" });
  const [submitted, setSubmitted] = useState(null);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!submitted) return undefined;
    let cancelled = false;
    const { q, mode, field, algorithm, page } = submitted;
    let path;
    let p;
    if (mode === "boolean") {
      path = "/api/search/boolean";
      p = { q, field, page, page_size: 10 };
    } else if (mode === "ranked") {
      path = "/api/search";
      p = { q, algorithm, field, page, page_size: 10 };
    } else {
      path = "/api/search/advanced";
      p = { q, mode, algorithm, field, page, page_size: 10 };
    }
    setLoading(true);
    setError("");
    get(path, p)
      .then((d) => !cancelled && setData(d))
      .catch((e) => {
        if (!cancelled) {
          setError(e.message);
          setData(null);
        }
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [submitted]);

  function submit(e) {
    e.preventDefault();
    if (!form.q.trim()) return;
    setSubmitted({ ...form, q: form.q.trim(), page: 1 });
  }

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="lg:col-span-2">
        <form onSubmit={submit} className="space-y-3">
          <input className={inputCls} value={form.q} onChange={set("q")} placeholder='e.g. "language model" AND retrieval NOT survey' />
          <select className={`${selectCls} w-full`} value={form.mode} onChange={set("mode")}>
            {MODES.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
          <div className="flex flex-wrap gap-3">
            <select className={selectCls} value={form.field} onChange={set("field")}>
              {FIELDS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
            <select className={selectCls} value={form.algorithm} onChange={set("algorithm")} disabled={form.mode === "boolean"}>
              {ALGOS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
            <button className={btnCls} type="submit">Search</button>
          </div>
        </form>

        {loading && <Spinner label="Searching..." />}
        <div className="mt-4"><ErrorBox message={error} /></div>

        {data && !loading && (
          <div className="mt-5">
            <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
              <strong>{data.total.toLocaleString()}</strong> results in {data.time_ms} ms
              <Badge tone="amber">{data.expanded_query ? `Expanded: ${data.expanded_query}` : `Parsed: ${data.parsed}`}</Badge>
            </div>
            {data.expansions && Object.keys(data.expansions).length > 0 && (
              <ul className="mt-2 text-xs text-slate-500">
                {Object.entries(data.expansions).map(([word, list]) => (
                  <li key={word}>{word} {"->"} {list.join(", ")}</li>
                ))}
              </ul>
            )}
            <div className="mt-4 space-y-4">
              {data.items.map((paper) => <PaperCard key={paper.arxiv_id} paper={paper} />)}
              {data.items.length === 0 && <p className="text-center text-slate-500">No papers matched.</p>}
            </div>
            <Pagination page={data.page} pages={data.pages} onPage={(p) => setSubmitted({ ...submitted, page: p })} />
          </div>
        )}
      </div>

      <Card title="Query syntax">
        <ul className="space-y-2 text-sm text-slate-600">
          <li><code className="rounded bg-slate-100 px-1">A AND B</code>, <code className="rounded bg-slate-100 px-1">A OR B</code>, <code className="rounded bg-slate-100 px-1">NOT A</code> (UPPERCASE operators, parentheses allowed)</li>
          <li><code className="rounded bg-slate-100 px-1">"neural network"</code> exact phrase</li>
          <li><code className="rounded bg-slate-100 px-1">"neural network"~5</code> proximity (within 5 words)</li>
          <li><code className="rounded bg-slate-100 px-1">retriev*</code>, <code className="rounded bg-slate-100 px-1">optimi?ation</code> wildcards</li>
          <li><code className="rounded bg-slate-100 px-1">title:retrieval</code>, <code className="rounded bg-slate-100 px-1">author:hinton</code>, <code className="rounded bg-slate-100 px-1">abstract:"language model"</code> fields</li>
        </ul>
      </Card>
    </div>
  );
}

function CompareTab({ initialQ }) {
  const [q, setQ] = useState(initialQ);
  const [field, setField] = useState("all");
  const [topK, setTopK] = useState(10);
  const [relevant, setRelevant] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function run(e) {
    e.preventDefault();
    if (!q.trim()) return;
    setLoading(true);
    setError("");
    try {
      setData(await get("/api/search/compare", { q: q.trim(), field, top_k: topK, relevant: relevant.trim() }));
    } catch (err) {
      setError(err.message);
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <form onSubmit={run} className="space-y-3">
        <input className={inputCls} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Query to run through TF-IDF, cosine and BM25" />
        <div className="flex flex-wrap gap-3">
          <select className={selectCls} value={field} onChange={(e) => setField(e.target.value)}>
            {FIELDS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
          <select className={selectCls} value={topK} onChange={(e) => setTopK(Number(e.target.value))}>
            {[5, 10, 20].map((k) => <option key={k} value={k}>Top {k}</option>)}
          </select>
          <button className={btnCls} type="submit">Compare</button>
        </div>
        <textarea
          className={inputCls}
          rows={2}
          value={relevant}
          onChange={(e) => setRelevant(e.target.value)}
          placeholder="Optional: arXiv ids you judge relevant (comma separated) to get precision / recall"
        />
      </form>

      {loading && <Spinner label="Running all three algorithms..." />}
      <div className="mt-4"><ErrorBox message={error} /></div>

      {data && !loading && (
        <div className="mt-6 space-y-6">
          <p className="text-xs text-slate-500">{data.judgments.note}</p>
          <div className="grid gap-4 lg:grid-cols-3">
            {Object.entries(data.algorithms).map(([algo, res]) => (
              <Card key={algo} title={algo.toUpperCase()}>
                <div className="mb-3 space-y-1 text-sm text-slate-600">
                  <div>{res.total_matches} matches | ranking time <strong>{res.rank_ms} ms</strong></div>
                  {res.metrics ? (
                    <div>
                      P@{data.top_k}: <strong>{res.metrics.precision_at_k}</strong> | Recall@{data.top_k}: <strong>{res.metrics.recall_at_k}</strong> | AP: <strong>{res.metrics.average_precision}</strong>
                    </div>
                  ) : (
                    <div className="text-xs text-slate-400">No relevance judgments, so no precision/recall.</div>
                  )}
                </div>
                <ol className="space-y-2 text-sm">
                  {res.results.map((r) => (
                    <li key={r.arxiv_id} className="flex gap-2">
                      <span className="w-5 shrink-0 text-slate-400">{r.rank}.</span>
                      <span className="flex-1 text-slate-800">{r.title}</span>
                      <span className="shrink-0 font-mono text-xs text-blue-800">{r.score.toFixed(3)}</span>
                    </li>
                  ))}
                </ol>
              </Card>
            ))}
          </div>

          <Card title="Rank of each paper under each algorithm">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500">
                  <tr><th className="py-2 pr-3">Paper</th><th className="px-3">TF-IDF</th><th className="px-3">Cosine</th><th className="px-3">BM25</th></tr>
                </thead>
                <tbody>
                  {data.rank_table.slice(0, 20).map((row) => (
                    <tr key={row.arxiv_id} className="border-t border-slate-100">
                      <td className="py-2 pr-3">{row.title}</td>
                      <td className="px-3">{row.ranks.tfidf ?? "-"}</td>
                      <td className="px-3">{row.ranks.cosine ?? "-"}</td>
                      <td className="px-3">{row.ranks.bm25 ?? "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-500">
              {Object.entries(data.top_k_overlap_jaccard).map(([pair, value]) => (
                <span key={pair}>Top-{data.top_k} overlap {pair.replaceAll("_", " ")}: <strong>{value ?? "-"}</strong></span>
              ))}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}

export default function AdvancedSearch() {
  const [params] = useSearchParams();
  const [tab, setTab] = useState(params.get("tab") === "compare" ? "compare" : "search");
  const initialQ = params.get("q") || "";

  return (
    <div>
      <PageTitle title="Advanced Search" subtitle="Boolean, phrase, proximity, wildcard, field, synonym and fuzzy queries, and algorithm comparison." />
      <div className="mb-6 flex gap-2 border-b border-slate-200">
        {[["search", "Search"], ["compare", "Compare algorithms"]].map(([id, label]) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
              tab === id ? "border-navy text-navy" : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "search" ? <SearchTab initialQ={initialQ} /> : <CompareTab initialQ={initialQ} />}
    </div>
  );
}