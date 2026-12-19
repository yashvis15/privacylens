import type { ReactNode } from "react";

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="py-16 text-center text-muted" role="status" aria-live="polite">
      <div className="mx-auto mb-3 h-1 w-40 overflow-hidden rounded-sm bg-line">
        <div className="h-1 w-1/3 bg-accent animate-pulse" />
      </div>
      {label}
    </div>
  );
}

export function ErrorState({ title = "Something went wrong", message, action }: { title?: string; message: string; action?: ReactNode }) {
  return (
    <div className="card p-6 max-w-xl mx-auto border-missing" role="alert">
      <h2 className="text-lg mb-1"><span aria-hidden="true">✕ </span>{title}</h2>
      <p className="text-muted mb-4">{message}</p>
      {action}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="card p-6 text-center text-muted">{children}</div>;
}
