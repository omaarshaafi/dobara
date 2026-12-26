import { Component, StrictMode, useEffect, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Outlet, Route, Routes, useLocation } from "react-router";
import "./index.css";
import { CasePage } from "./pages/CasePage";
import { Cases } from "./pages/Cases";
import { Check } from "./pages/Check";
import { Landing } from "./pages/Landing";
import { Method } from "./pages/Method";
import { ToastProvider, useTitle } from "./ui";

function Layout() {
  const { pathname } = useLocation();
  // Braces matter: newer browsers return a promise from scrollTo, and React would call it as a cleanup.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  const nav = ({ isActive }: { isActive: boolean }) =>
    `inline-flex min-h-11 items-center px-1 font-medium underline-offset-8 hover:underline ${isActive ? "underline decoration-2" : ""}`;
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-paper focus:p-3">Skip to content</a>
      <header className="mx-auto flex w-full max-w-7xl flex-wrap items-center justify-between gap-x-6 px-4 py-3 sm:px-8">
        <Link to="/" className="flex items-baseline gap-2" aria-label="Dobara home">
          <span lang="hi" className="font-hindi text-[1.75rem] leading-none font-extrabold text-action">दोबारा</span>
          <span className="text-xl font-semibold">Dobara</span>
        </Link>
        <nav aria-label="Main" className="flex items-center gap-5">
          <NavLink to="/method" className={nav}>How it works</NavLink>
          <NavLink to="/cases" className={nav}>My cases</NavLink>
          <Link to="/check" className="btn btn-main hidden sm:inline-flex">Check a claim</Link>
        </nav>
      </header>
      <main id="main" className="grow"><Boundary key={pathname}><Outlet /></Boundary></main>
      <footer className="mt-20 border-t border-line">
        <div className="mx-auto grid max-w-7xl gap-6 px-4 py-8 text-soft sm:px-8 md:grid-cols-2">
          <p className="max-w-prose">
            Dobara gives you information to act on. It is not a law firm, and it can be wrong. Read the clauses it points to
            before you send anything. Rules checked on 26 December 2026.
          </p>
          <p className="max-w-prose md:justify-self-end">
            Sample letters, people and the sample insurer are fictional. Cases are deleted after 24 hours, or as soon as you delete them.
          </p>
        </div>
      </footer>
    </div>
  );
}

class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="mx-auto max-w-7xl px-4 py-20 sm:px-8">
        <h1 className="text-4xl">This page stopped working</h1>
        <p className="mt-3">Your case is safe on the server. Reload the page to open it again.</p>
        <button type="button" className="btn btn-main mt-6" onClick={() => location.reload()}>Reload</button>
      </div>
    );
  }
}

function NotFound() {
  useTitle("Page not found");
  return (
    <div className="mx-auto max-w-7xl px-4 py-20 sm:px-8">
      <h1 className="text-4xl">This page does not exist</h1>
      <p className="mt-3">The link may be old or mistyped. <Link className="link" to="/">Go to the home page</Link></p>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Landing />} />
            <Route path="check" element={<Check />} />
            <Route path="cases" element={<Cases />} />
            <Route path="case/:id" element={<CasePage />} />
            <Route path="method" element={<Method />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  </StrictMode>,
);
