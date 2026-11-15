import { Link, NavLink, Outlet } from "react-router-dom";
import { Activity, Database, Download, GraduationCap, Layers, Search, SlidersHorizontal, Tags } from "lucide-react";

const NAV = [
  { to: "/", label: "Search", icon: Search, end: true },
  { to: "/advanced", label: "Advanced Search", icon: SlidersHorizontal },
  { to: "/index", label: "Index Explorer", icon: Database },
  { to: "/classify", label: "Classification", icon: Tags },
  { to: "/similar", label: "Similar Papers", icon: Layers },
  { to: "/crawler", label: "Crawler", icon: Download },
  { to: "/analytics", label: "Analytics", icon: Activity },
];

function Logo() {
  return (
    <Link to="/" className="flex items-center gap-2 text-white">
      <GraduationCap className="h-6 w-6" />
      <span className="font-serif text-xl font-semibold">ScholarFind</span>
    </Link>
  );
}

export default function Layout() {
  return (
    <div className="min-h-screen md:pl-60">
      <aside className="fixed inset-y-0 left-0 hidden w-60 flex-col bg-navy px-4 py-6 md:flex">
        <Logo />
        <p className="mt-1 px-1 text-xs text-blue-200">Research paper discovery</p>
        <nav className="mt-8 flex flex-col gap-1">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${
                  isActive ? "bg-white/15 font-medium text-white" : "text-blue-100 hover:bg-white/10"
                }`
              }
            >
              <Icon className="h-4 w-4" /> {label}
            </NavLink>
          ))}
        </nav>
        <p className="mt-auto px-1 text-xs text-blue-300">Data: arXiv API</p>
      </aside>

      <header className="bg-navy px-4 py-3 md:hidden">
        <Logo />
        <nav className="mt-3 flex gap-2 overflow-x-auto pb-1">
          {NAV.map(({ to, label, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `whitespace-nowrap rounded-full px-3 py-1 text-xs ${
                  isActive ? "bg-white text-navy" : "bg-white/10 text-blue-100"
                }`
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-6 md:px-8 md:py-8">
        <Outlet />
      </main>
    </div>
  );
}