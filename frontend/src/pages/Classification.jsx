import { useEffect, useState } from "react";
import { Card, ErrorBox, PageTitle, Spinner, btnCls, inputCls } from "../components/ui.jsx";
import { get, post } from "../api.js";

function Bars({ items }) {
  return (
    <div className="space-y-2">
      {items.map((p) => (
        <div key={p.category}>
          <div className="flex justify-between text-xs text-slate-600">
            <span>{p.category} - {p.name}</span>
            <span>{(p.probability * 100).toFixed(1)}%</span>
          </div>
          <div className="mt-1 h-2 rounded-full bg-slate-100">
            <div className="h-2 rounded-full bg-blue-700" style={{ width: `${p.probability * 100}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}

export default function Classification() {
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [evalData, setEvalData] = useState(null);
  const [evalError, setEvalError] = useState("");
  const [model, setModel] = useState("naive_bayes");

  useEffect(() => {
    get("/api/classify/evaluate").then(setEvalData).catch((e) => setEvalError(e.message));
  }, []);

  async function classify(e) {
    e.preventDefault();
    if (text.trim().length < 3) return;
    setBusy(true);
    setError("");
    try {
      setResult(await post("/api/classify", { text }));
    } catch (err) {
      setError(err.message);
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  const metrics = evalData ? evalData[model] : null;

  return (
    <div className="space-y-6">
      <PageTitle title="Document Classification" subtitle="Predict the arXiv category of a paper with Naive Bayes and K-Nearest Neighbours." />

      <Card title="Classify a title or abstract">
        <form onSubmit={classify} className="space-y-3">
          <textarea className={inputCls} rows={5} value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste a paper title and abstract here..." />
          <button className={btnCls} type="submit" disabled={busy}>{busy ? "Classifying..." : "Classify"}</button>
        </form>
        <div className="mt-3"><ErrorBox message={error} /></div>

        {result && (
          <div className="mt-5 grid gap-4 md:grid-cols-2">
            <div className="rounded-lg border border-slate-200 p-4">
              <div className="text-xs font-semibold uppercase text-slate-500">Naive Bayes</div>
              <div className="mb-3 font-serif text-xl text-navy">{result.naive_bayes.prediction}</div>
              <Bars items={result.naive_bayes.probabilities} />
            </div>
            <div className="rounded-lg border border-slate-200 p-4">
              <div className="text-xs font-semibold uppercase text-slate-500">KNN (k = {result.knn.k})</div>
              <div className="mb-3 font-serif text-xl text-navy">{result.knn.prediction}</div>
              <Bars items={result.knn.probabilities} />
              <div className="mt-4 text-xs font-semibold uppercase text-slate-500">Nearest papers</div>
              <ul className="mt-1 space-y-1 text-xs text-slate-600">
                {result.knn.neighbors.map((n) => (
                  <li key={n.arxiv_id}>[{n.category}] {n.title} ({n.similarity})</li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </Card>

      <Card title="Model evaluation (held-out test set)">
        <ErrorBox message={evalError} />
        {!evalData && !evalError && <Spinner />}
        {evalData && (
          <div>
            <p className="mb-3 text-xs text-slate-500">
              Trained on {evalData.train_size} papers, tested on {evalData.test_size}. {evalData.note}
            </p>
            <div className="mb-4 flex gap-2">
              {[["naive_bayes", "Naive Bayes"], ["knn", "KNN"]].map(([id, label]) => (
                <button key={id} onClick={() => setModel(id)} className={`rounded-lg px-3 py-1.5 text-sm ${model === id ? "bg-navy text-white" : "border border-slate-300 bg-white text-slate-700"}`}>
                  {label}
                </button>
              ))}
            </div>
            <div className="mb-4 text-sm text-slate-700">
              Accuracy: <strong>{(metrics.accuracy * 100).toFixed(1)}%</strong> | Macro F1: <strong>{metrics.macro_f1}</strong>
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-xs uppercase text-slate-500">
                    <tr><th className="py-2">Category</th><th>Precision</th><th>Recall</th><th>F1</th><th>Support</th></tr>
                  </thead>
                  <tbody>
                    {evalData.classes.map((c) => (
                      <tr key={c} className="border-t border-slate-100">
                        <td className="py-1.5 font-mono">{c}</td>
                        <td>{metrics.per_class[c].precision}</td>
                        <td>{metrics.per_class[c].recall}</td>
                        <td>{metrics.per_class[c].f1}</td>
                        <td>{metrics.per_class[c].support}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="overflow-x-auto">
                <div className="mb-1 text-xs uppercase text-slate-500">Confusion matrix (rows = actual, columns = predicted)</div>
                <table className="text-center text-sm">
                  <thead>
                    <tr><th></th>{evalData.classes.map((c) => <th key={c} className="px-2 font-mono text-xs">{c}</th>)}</tr>
                  </thead>
                  <tbody>
                    {metrics.confusion_matrix.map((row, i) => (
                      <tr key={evalData.classes[i]}>
                        <th className="pr-2 text-right font-mono text-xs">{evalData.classes[i]}</th>
                        {row.map((v, j) => (
                          <td key={j} className={`px-2 py-1 ${i === j ? "bg-blue-100 font-semibold text-blue-900" : v > 0 ? "bg-amber-50" : ""}`}>{v}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}