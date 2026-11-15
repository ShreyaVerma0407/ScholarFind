import { useEffect, useRef, useState } from "react";
import { Search } from "lucide-react";
import { get } from "../api.js";

export default function SearchBox({ initial = "", onSubmit, large = false, placeholder }) {
  const [value, setValue] = useState(initial);
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const boxRef = useRef(null);

  useEffect(() => setValue(initial), [initial]);

  useEffect(() => {
    if (!open || value.trim().length < 2) {
      setItems([]);
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const data = await get("/api/suggest/autocomplete", { q: value, limit: 6 });
        if (!cancelled) setItems(data.suggestions);
      } catch {
        if (!cancelled) setItems([]);
      }
    }, 200);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [value, open]);

  useEffect(() => {
    const onDown = (e) => {
      if (boxRef.current && !boxRef.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, []);

  function submit(e) {
    e.preventDefault();
    const q = value.trim();
    if (!q) return;
    setOpen(false);
    onSubmit(q);
  }

  return (
    <form onSubmit={submit} className="relative w-full" ref={boxRef}>
      <div
        className={`flex items-center gap-3 rounded-xl border border-slate-300 bg-white shadow-sm transition focus-within:border-blue-600 focus-within:ring-2 focus-within:ring-blue-100 ${
          large ? "px-5 py-4" : "px-4 py-2.5"
        }`}
      >
        <Search className="h-5 w-5 shrink-0 text-slate-400" />
        <input
          value={value}
          onChange={(e) => {
            setValue(e.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          placeholder={placeholder || "Search papers by keyword, phrase, title or author"}
          className={`w-full bg-transparent outline-none placeholder:text-slate-400 ${large ? "text-lg" : "text-base"}`}
        />
        <button type="submit" className="rounded-lg bg-navy px-4 py-1.5 text-sm font-medium text-white transition hover:bg-blue-800">
          Search
        </button>
      </div>
      {open && items.length > 0 && (
        <ul className="absolute z-20 mt-1 w-full overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lg">
          {items.map((s) => (
            <li key={`${s.type}-${s.text}`}>
              <button
                type="button"
                onClick={() => {
                  setValue(s.text);
                  setOpen(false);
                  onSubmit(s.text);
                }}
                className="flex w-full items-center justify-between px-4 py-2 text-left text-sm hover:bg-slate-50"
              >
                <span>{s.text}</span>
                <span className="text-xs text-slate-400">{s.type === "history" ? "recent search" : "term"}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </form>
  );
}