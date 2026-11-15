import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, ErrorBox, PageTitle, Spinner, StatCard } from "../components/ui.jsx";
import { get } from "../api.js";

const NAVY = "#0b2a5b";
const BLUE = "#2563eb";

export default function Analytics() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [evaluation, setEvaluation] = useState(null);
  const [evalError, setEvalError] = useState("");

  useEffect(() => {
    get("/api/analytics").then(setData).catch((e) => setError(e.message));
    get("/api/evaluate").then(setEvaluation).catch((e) => setEvalError(e.message));
  }, []);

  if (error) return <ErrorBox message={error} />;
  if (!data) return <Spinner />;

  const categoryData = data.category_distribution.map((c) => ({ name: c.category, papers: c.papers }));
  const perfData = data.algorithm_performance.map((a) => ({ name: a.algorithm, avg_ms: a.avg_ms }));
  const recent = [...data.recent_searches].reverse().map((s, i) => ({ n: i + 1, ms: s.response_ms }));
  const noSearches = data.total_searches === 0;

  return (
    <div className="space-y-6">
      <PageTitle title="Analytics Dashboard" subtitle="Computed live from the database, the index and the search log." />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Collected papers" value={data.total_papers} />
        <StatCard label="Indexed documents" value={data.indexed_documents} />
        <StatCard label="Unique terms" value={data.unique_terms} />
        <StatCard label="Searches" value={data.total_searches} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Papers per category">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={categoryData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" fontSize={12} />
                <YAxis fontSize={12} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="papers" fill={NAVY} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="Average response time per algorithm (ms)">
          {noSearches ? (
            <p className="py-10 text-center text-sm text-slate-500">No searches yet. Run some searches first.</p>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={perfData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="name" fontSize={12} />
                  <YAxis fontSize={12} />
                  <Tooltip />
                  <Bar dataKey="avg_ms" fill={BLUE} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card title="Response time of recent searches (ms)">
          {noSearches ? (
            <p className="py-10 text-center text-sm text-slate-500">No searches yet.</p>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={recent}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="n" fontSize={12} />
                  <YAxis fontSize={12} />
                  <Tooltip />
                  <Line type="monotone" dataKey="ms" stroke={NAVY} dot={false} strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card title="Most searched terms">
          {data.top_queries.length === 0 ? (
            <p className="py-10 text-center text-sm text-slate-500">No searches yet.</p>
          ) : (
            <ol className="space-y-2 text-sm">
              {data.top_queries.map((t, i) => (
                <li key={t.query} className="flex justify-between">
                  <span><span className="mr-2 text-slate-400">{i + 1}.</span>{t.query}</span>
                  <span className="text-slate-500">{t.count}x</span>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>

      <Card title="Algorithm performance">
        {data.algorithm_performance.length === 0 ? (
          <p className="text-sm text-slate-500">No searches logged yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr><th className="py-2">Algorithm</th><th>Searches</th><th>Avg ms</th><th>Min ms</th><th>Max ms</th><th>Avg results</th></tr>
              </thead>
              <tbody>
                {data.algorithm_performance.map((a) => (
                  <tr key={a.algorithm} className="border-t border-slate-100">
                    <td className="py-1.5 font-mono">{a.algorithm}</td>
                    <td>{a.searches}</td><td>{a.avg_ms}</td><td>{a.min_ms}</td><td>{a.max_ms}</td><td>{a.avg_results}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title="Retrieval quality (from your relevance judgments)">
        <ErrorBox message={evalError} />
        {evaluation && (
          <div className="text-sm">
            <p className="text-slate-500">{evaluation.note}</p>
            {evaluation.mean && (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left">
                  <thead className="text-xs uppercase text-slate-500">
                    <tr><th className="py-2">Algorithm</th><th>Precision@{evaluation.top_k}</th><th>Recall@{evaluation.top_k}</th><th>MAP</th></tr>
                  </thead>
                  <tbody>
                    {Object.entries(evaluation.mean).map(([algo, m]) => (
                      <tr key={algo} className="border-t border-slate-100">
                        <td className="py-1.5 font-mono">{algo}</td>
                        <td>{m.precision_at_k}</td><td>{m.recall_at_k}</td><td>{m.average_precision}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-2 text-xs text-slate-400">Mean over {evaluation.judged_queries} judged queries.</p>
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}