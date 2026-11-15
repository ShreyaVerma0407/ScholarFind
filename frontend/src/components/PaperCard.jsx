import { ExternalLink, FileText, Layers } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "./ui.jsx";

export default function PaperCard({ paper }) {
  const authors =
    paper.authors.length > 6
      ? `${paper.authors.slice(0, 6).join(", ")} +${paper.authors.length - 6} more`
      : paper.authors.join(", ");
  const hasScore = typeof paper.score === "number";
  const hasSimilarity = typeof paper.similarity === "number";

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-blue-300 hover:shadow-md">
      <div className="flex items-start justify-between gap-4">
        <h3 className="font-serif text-lg font-semibold leading-snug text-navy">
          <a href={paper.abs_url} target="_blank" rel="noreferrer" className="hover:underline">
            {paper.title}
          </a>
        </h3>
        {(hasScore || hasSimilarity) && (
          <div className="shrink-0 text-right">
            {paper.rank && <div className="text-xs text-slate-400">#{paper.rank}</div>}
            <div className="rounded-md bg-blue-50 px-2 py-0.5 text-xs font-semibold text-blue-800">
              {hasScore ? paper.score.toFixed(4) : paper.similarity.toFixed(4)}
            </div>
          </div>
        )}
      </div>
      <p className="mt-1 text-sm text-slate-600">{authors}</p>
      <p className="mt-3 text-sm leading-relaxed text-slate-700">{paper.snippet}</p>

      {paper.matched_terms && paper.matched_terms.length > 0 && (
        <p className="mt-2 text-xs text-slate-500">Matched terms: {paper.matched_terms.join(", ")}</p>
      )}
      {paper.shared_terms && paper.shared_terms.length > 0 && (
        <p className="mt-2 text-xs text-slate-500">Shared terms: {paper.shared_terms.join(", ")}</p>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Badge>{paper.primary_category}</Badge>
        <Badge tone="slate">{paper.published.slice(0, 10)}</Badge>
        <span className="mx-1 hidden text-slate-300 sm:inline">|</span>
        <a href={paper.abs_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-blue-700 hover:underline">
          <ExternalLink className="h-3.5 w-3.5" /> Abstract
        </a>
        <a href={paper.pdf_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-blue-700 hover:underline">
          <FileText className="h-3.5 w-3.5" /> PDF
        </a>
        <Link to={`/similar?id=${encodeURIComponent(paper.arxiv_id)}`} className="inline-flex items-center gap-1 text-xs text-blue-700 hover:underline">
          <Layers className="h-3.5 w-3.5" /> Similar papers
        </Link>
      </div>
    </article>
  );
}