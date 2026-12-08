import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <div className="card mx-auto max-w-xl text-center">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="mt-2 text-ink-muted">That route does not exist.</p>
      <Link to="/" className="btn-primary mt-4">
        Back to sync
      </Link>
    </div>
  );
}
