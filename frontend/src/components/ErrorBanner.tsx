import type { ReactNode } from "react";

export function ErrorBanner({
  message,
  onRetry,
  children,
}: {
  message: string;
  onRetry?: () => void;
  children?: ReactNode;
}) {
  return (
    <div role="alert" className="rounded-xl border border-danger/40 bg-danger/10 p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-danger">{message}</p>
        {onRetry ? (
          <button type="button" className="btn-secondary" onClick={onRetry}>
            Retry
          </button>
        ) : null}
      </div>
      {children}
    </div>
  );
}
