import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes } from "react-router-dom";
import { FeedbackLink } from "./components/FeedbackLink";
import { api } from "./lib/api";
import { isLoggedIn, logout } from "./lib/auth";
import type { AllTime as A, Me, Season as S } from "./lib/types";
import { useApi } from "./lib/useApi";
import AllTime from "./pages/AllTime";
import Callback from "./pages/Callback";
import Season from "./pages/Season";
import SignIn from "./pages/SignIn";
import Weeks from "./pages/Weeks";

function Dashboard({ view }: { view: "season" | "weeks" | "alltime" }) {
  const me = useApi<Me>("/me");
  // the chosen season survives switching tabs (each route mounts its own Dashboard)
  const [year, setYearState] = useState<number | null>(() => Number(sessionStorage.getItem("steps.year")) || null);
  const setYear = (y: number) => { sessionStorage.setItem("steps.year", String(y)); setYearState(y); };
  useEffect(() => {
    const seasons = me.data?.seasons ?? [];
    if (seasons.length && (year == null || !seasons.includes(year))) setYearState(seasons[seasons.length - 1]);
  }, [me.data, year]);
  const season = useApi<S>(view !== "alltime" && year ? `/season/${year}` : null);
  const all = useApi<A>(view === "alltime" ? "/alltime" : null);
  const err = me.error || season.error || all.error;
  return (
    <div className="shell">
      <header className="top">
        <span className="brand"><img src="/favicon.svg" alt="" width="22" height="22" />Step Challenge</span>
        <nav>
          <NavLink to="/" end>Season</NavLink>
          <NavLink to="/weeks">Weeks</NavLink>
          <NavLink to="/all-time">All time</NavLink>
        </nav>
        <button className="link" onClick={() => logout()}>Sign out</button>
      </header>
      {view !== "alltime" && me.data && me.data.seasons.length > 1 && (
        <div className="filters" role="group" aria-label="Season">
          {me.data.seasons.map((y) => (
            <button key={y} className={y === year ? "chip on" : "chip"} aria-pressed={y === year}
                    onClick={() => setYear(y)}>{y}</button>
          ))}
        </div>
      )}
      <main className={season.loading || all.loading ? "refreshing" : ""}>
        {err && <p className="error">{err}</p>}
        {view === "season" && season.data && me.data && <Season s={season.data} me={me.data} />}
        {view === "weeks" && season.data && me.data && <Weeks s={season.data} me={me.data} />}
        {view === "alltime" && all.data && <AllTime a={all.data} />}
        {!err && !season.data && !all.data && <p className="muted">Loading…</p>}
      </main>
      <footer className="foot">
        <FeedbackLink className="link" send={(b) => api<{ id: string }>("/feedback", { method: "POST", body: JSON.stringify(b) })} />
      </footer>
    </div>
  );
}

const authed = (view: "season" | "weeks" | "alltime") =>
  isLoggedIn() ? <Dashboard view={view} /> : <Navigate to="/signin" replace />;

export default function App() {
  return (
    <Routes>
      <Route path="/auth/callback" element={<Callback />} />
      <Route path="/signin" element={<SignIn />} />
      <Route path="/" element={authed("season")} />
      <Route path="/weeks" element={authed("weeks")} />
      <Route path="/all-time" element={authed("alltime")} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
