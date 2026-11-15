import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import PaperCard from "../components/PaperCard.jsx";
import { Badge, Card, ErrorBox, PageTitle, Spinner, btnCls, inputCls } from "../components/ui.jsx";
import { get } from "../api.js";

export default function SimilarPapers() {
  const [params, setParams] = useSearchParams();
  const id = params.get("id") || "";

  const [query, setQuery] = useState("");
  const [choices, setChoices] = useState([]);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [threshold, setThreshold] = useState(0.8);
  const [dups, setDups] = useState(null);
  const [dupBusy, setDupBusy] = useState(false);
  const [dupError, setDupError] = useState("");

  useEffect(() => {
    if (!id) {
      setResult(null);
      return undefined;
    }
    let cancelled = false;
    setLoading(true);
    setError("");
    get("/api/similar", { arxiv_id: id, limit: 10 })
      .then((d) => !cancelled && setResult(d))
      .catch((e) => {
        if (!cancelled) {
          setError(e.message);
          setResult(null);
        }
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [id]);

  async function findPapers(e) {
    e.preventDefault();
    if (!query.trim()) return;
    setError("");
    try {
      const d = await get("/api/papers", { q: query.trim(), page_size: 8 });
      setChoices(d.items);
      if (d.items.length === 0) setError("No papers contain that text.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function findDuplicates() {
    setDupBusy(true);
    setDupError("");
    try {
      setDups(await get("/api/duplicates", { threshold, limit: 30 }));
    } catch (err) {
      setDupError(err.message);
    } finally {
      setDupBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageTitle title="Similar Papers" subtitle="Recommendations from TF-IDF vectors and cosine similarity of title + abstract." />

      <Card title="Choose a paper">
        <form onSubmit={findPapers} className="flex gap-2">
          <input className={inputCls} placeholder="Find a paper by words in its title, abstract or authors" value={query} onChange={(e) => setQuery(e.target.value)} />
          <button className={btnCls} type="submit">Find</button>
        </form>
        {choices.length > 0 && (
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {choices.map((p) => (
              <li key={p.arxiv_id}>
                <button
                  className="w-full py-2 text-left hover:text-blue-700"
                  onClick={() => {
                    setParams({ id: p.arxiv_id });
                    setChoices([]);
                  }}
                >
                  <span className="mr-2 font-mono text-xs text-slate-400">{p.arxiv_id}</span>
                  {p.title}
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <ErrorBox message={error} />
      {loading && <Spinner label="Computing similarity..." />}

      {result && !loading && (
        <div>
          <div className="mb-4 text-sm text-slate-600">
            Papers similar to <strong>{result.source.title}</strong> <Badge>{result.source.primary_category}</Badge>
          </div>
          {result.items.length === 0 ? (
            <p className="text-slate-500">No similar papers found.</p>
          ) : (
            <div className="space-y-4">
              {result.items.map((p) => <PaperCard key={p.arxiv_id} paper={p} />)}
            </div>
          )}
        </div>
      )}

      <Card title="Near-duplicate detection">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <label className="text-slate-600">Similarity threshold</label>
          <input type="number" min="0.3" max="1" step="0.05" value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} className={`${inputCls} w-24`} />
          <button className={btnCls} onClick={findDuplicates} disabled={dupBusy}>{dupBusy ? "Scanning..." : "Find duplicates"}</button>
        </div>
        <div className="mt-3"><ErrorBox message={dupError} /></div>
        {dups && (
          <div className="mt-4 text-sm">
            <p className="text-slate-600">{dups.total_pairs} pair(s) at or above {dups.threshold}.</p>
            <ul className="mt-2 space-y-3">
              {dups.items.map((d) => (
                <li key={`${d.a.arxiv_id}-${d.b.arxiv_id}`} className="rounded-lg border border-slate-200 p-3">
                  <Badge tone="amber">{d.similarity}</Badge>
                  <div className="mt-1">{d.a.title}</div>
                  <div className="text-slate-600">{d.b.title}</div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </Card>
    </div>
  );
}