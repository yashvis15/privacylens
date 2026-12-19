import type { ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";

export const DISCLAIMER = "PrivacyLens gives guidance, not legal advice. Check important decisions with a qualified lawyer.";

export default function Layout({ children }: { children: ReactNode }) {
  const nav = ({ isActive }: { isActive: boolean }) =>
    `text-sm no-underline px-1 py-1 ${isActive ? "text-ink font-semibold border-b-2 border-accent" : "text-muted hover:text-ink"}`;
  return (
    <div className="min-h-screen flex flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 btn btn-secondary">
        Skip to content
      </a>
      <header className="bg-surface border-b border-line">
        <div className="mx-auto max-w-6xl px-4 h-14 flex items-center justify-between gap-4">
          <Link to="/" className="font-bold text-ink no-underline flex items-center gap-2">
            <svg width="22" height="22" viewBox="0 0 32 32" aria-hidden="true">
              <rect width="32" height="32" rx="6" fill="var(--color-accent)" />
              <circle cx="14" cy="14" r="7" fill="none" stroke="#fff" strokeWidth="3" />
              <path d="M19 19l6 6" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
            </svg>
            PrivacyLens
          </Link>
          <nav aria-label="Main" className="flex gap-4">
            <NavLink to="/" end className={nav}>Check a document</NavLink>
            <NavLink to="/evaluation" className={nav}>How well does it work?</NavLink>
          </nav>
        </div>
      </header>
      <main id="main" className="flex-1 mx-auto w-full max-w-6xl px-4 py-8">{children}</main>
      <footer className="border-t border-line bg-surface">
        <div className="mx-auto max-w-6xl px-4 py-4 text-sm text-muted flex flex-col sm:flex-row gap-2 justify-between">
          <p><strong className="text-ink">Not legal advice.</strong> {DISCLAIMER}</p>
          <p>Checks against PIPEDA, Schedule 1</p>
        </div>
      </footer>
    </div>
  );
}
