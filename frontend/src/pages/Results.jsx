import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import SearchBox from "../components/SearchBox.jsx";
import PaperCard from "../components/PaperCard.jsx";
import { Badge, ErrorBox, Pagination, Spinner, selectCls } from "../components/ui.jsx";
import { get } from "../api.js";

const ALGORITHMS = [
  ["bm25", "BM25"],
  ["tfidf", "TF-IDF"],
  ["cosine", "Cosine similarity"],
];
const FIELDS = [
  ["all", "All fields"],
  ["title", "Title"],
  ["author", "Author"],
  ["abstract", "Abstract"],
];

export default function Results() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") || "";
  const algorithm = params.get("algorithm") || "bm25";
  const field = params.get("field") || "all";
  const category = params.get("category") || "";
  const page = Number(params.get("page") || 1);

  const [categories, setCategories] = useState([]);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [related, setRelated] = useState([]);
  const [spell, setSpell] = useState(null);

  function update(changes) {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([key, value]) => {
      if (value) next.set(key, value);
      else next.delete(key);
    });
    setParams(next);
  }

  useEffect(() => {
    get("/api/categories").then(setCategories).catch(() => setCategories([]));
  }, []);

  useEffect(() => {
    if (!q) return undefined;
    let cancelled = false;
    setLoading(true);
    setError("");
    get("/api/search", { q, algorithm, field, category, page, page_size: 10 })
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
  }, [q, algorithm, field, category, page]);

  useEffect(() => {
    if (!q) return undefined;
    let cancelled = false;
    get("/api/suggest/related", { q, limit: 8 })
      .then((d) => !cancelled && setRelated(d.keywords))
      .catch(() => !cancelled && setRelated([]));
    return () => {
      cancelled = true;
    };
  }, [q]);

  useEffect(() => {
    setSpell(null);
    if (!q || !data || data.total > 3) return undefined;
    let cancelled = false;
    get("/api/suggest/spelling", { q })
      .then((d) => !cancelled && setSpell(d.suggestion))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [q, data && data.total]);

  return (
    <div>
      <SearchBox initial={q} onSubmit={(newQ) => update({ q: newQ, page: "" })} />

      <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">
        <select className={selectCls} value={algorithm} onChange={(e) => update({ algorithm: e.target.value, page: "" })}>
          {ALGORITHMS.map(([id, name]) => (
            <option key={id} value={id}>{name}</option>
          ))}
        </select>
        <select className={selectCls} value={field} onChange={(e) => update({ field: e.target.value, page: "" })}>
          {FIELDS.map(([id, name]) => (
            <option key={id} value={id}>{name}</option>
          ))}
        </select>
        <select className={selectCls} value={category} onChange={(e) => update({ category: e.target.value, page: "" })}>
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c.code} value={c.code}>{c.code} - {c.name}</option>
          ))}
        </select>
        {q && (
          <Link to={`/advanced?tab=compare&q=${encodeURIComponent(q)}`} className="ml-auto text-blue-700 hover:underline">
            Compare algorithms for this query
          </Link>
        )}
      </div>

      {!q && <p className="mt-10 text-center text-slate-500">Enter a query to start searching.</p>}
      {loading && <Spinner label="Searching..." />}
      <div className="mt-4"><ErrorBox message={error} /></div>

      {data && !loading && (
        <div className="mt-4">
          <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
            <span>
              <strong>{data.total.toLocaleString()}</strong> results in {data.time_ms} ms
            </span>
            <Badge tone="slate">{ALGORITHMS.find((a) => a[0] === data.algorithm)?.[1]}</Badge>
            {data.mode === "structured" && <Badge tone="amber">Parsed: {data.parsed}</Badge>}
          </div>

          {data.ignored_terms.length > 0 && (
            <p className="mt-2 text-xs text-slate-500">Ignored (stop words): {data.ignored_terms.join(", ")}</p>
          )}
          {spell && (
            <p className="mt-3 text-sm">
              Did you mean{" "}
              <button className="font-medium text-blue-700 underline" onClick={() => update({ q: spell, page: "" })}>
                {spell}
              </button>
              ?
            </p>
          )}
          {related.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
              <span className="text-slate-500">Related keywords:</span>
              {related.map((k) => (
                <button
                  key={k.keyword}
                  onClick={() => update({ q: `${q} ${k.keyword}`, page: "" })}
                  className="rounded-full border border-slate-200 bg-white px-3 py-0.5 text-slate-700 transition hover:border-blue-300"
                  title="Add this keyword to the query"
                >
                  {k.keyword}
                </button>
              ))}
            </div>
          )}

          {data.items.length === 0 ? (
            <p className="mt-10 text-center text-slate-500">No papers matched this query.</p>
          ) : (
            <div className="mt-5 space-y-4">
              {data.items.map((paper) => (
                <PaperCard key={paper.arxiv_id} paper={paper} />
              ))}
            </div>
          )}
          <Pagination page={data.page} pages={data.pages} onPage={(p) => update({ page: String(p) })} />
        </div>
      )}
    </div>
  );
}