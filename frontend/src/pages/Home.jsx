import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { GraduationCap } from "lucide-react";
import SearchBox from "../components/SearchBox.jsx";
import { StatCard } from "../components/ui.jsx";
import { get } from "../api.js";

const EXAMPLES = [
  "neural information retrieval",
  '"language model" AND retrieval',
  "title:transformer",
  "retriev*",
  '"image segmentation"~3',
];

export default function Home() {
  const navigate = useNavigate();
  const [stats, setStats] = useState(null);

  useEffect(() => {
    get("/api/index/stats").then(setStats).catch(() => setStats(null));
  }, []);

  const go = (q) => navigate(`/search?q=${encodeURIComponent(q)}`);

  return (
    <div className="pt-6 md:pt-14">
      <div className="text-center">
        <GraduationCap className="mx-auto h-12 w-12 text-navy" />
        <h1 className="mt-3 font-serif text-4xl font-semibold text-navy">ScholarFind</h1>
        <p className="mt-2 text-slate-500">Search arXiv research papers in AI, machine learning, vision, language and retrieval.</p>
      </div>

      <div className="mx-auto mt-8 max-w-3xl">
        <SearchBox large onSubmit={go} />
        <div className="mt-4 flex flex-wrap items-center justify-center gap-2 text-sm">
          <span className="text-slate-400">Try:</span>
          {EXAMPLES.map((q) => (
            <button
              key={q}
              onClick={() => go(q)}
              className="rounded-full border border-slate-200 bg-white px-3 py-1 text-slate-600 transition hover:border-blue-300 hover:text-navy"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {stats && (
        <div className="mx-auto mt-12 grid max-w-3xl grid-cols-2 gap-3 md:grid-cols-4">
          <StatCard label="Papers indexed" value={stats.total_documents} />
          <StatCard label="Unique terms" value={stats.unique_terms} />
          <StatCard label="Avg. length (terms)" value={stats.avg_doc_length} />
          <StatCard label="Index build (ms)" value={stats.build_ms} />
        </div>
      )}
    </div>
  );
}