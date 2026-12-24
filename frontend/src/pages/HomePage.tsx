import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError } from "@/api/client";
import { useJob, useSyncUser } from "@/api/queries";
import { ErrorBanner } from "@/components/ErrorBanner";
import { ProgressStepper } from "@/components/ProgressStepper";
import { USERNAME_KEY } from "@/lib/username";

export function HomePage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [username, setUsername] = useState(() => localStorage.getItem(USERNAME_KEY) ?? "");
  const [jobId, setJobId] = useState<number | null>(null);
  const sync = useSyncUser();
  const job = useJob(jobId);

  useEffect(() => {
    if (job.data?.status === "done" && jobId !== null) {
      const normalized = username.trim().toLowerCase();
      localStorage.setItem(USERNAME_KEY, normalized);
      // The games/skills/weaknesses queries were likely cached moments before
      // the sync finished; force them to refetch so new games show immediately.
      void queryClient.invalidateQueries({
        predicate: (query) => query.queryKey[0] !== "job",
      });
      navigate(`/u/${normalized}`);
    }
  }, [job.data?.status, jobId, navigate, queryClient, username]);

  const start = (name: string) => {
    const normalized = name.trim().toLowerCase();
    if (!normalized) {
      return;
    }
    setUsername(normalized);
    sync.mutate(normalized, {
      onSuccess: (data) => {
        localStorage.setItem(USERNAME_KEY, normalized);
        setJobId(data.job_id);
      },
    });
  };

  const error = sync.error;
  const errorMessage =
    error instanceof ApiError
      ? error.code === "rate_limited"
        ? "Too many sync requests. Wait a few minutes and try again."
        : error.message
      : error
        ? "Could not start the sync."
        : null;

  const running = jobId !== null && job.data?.status !== "done" && job.data?.status !== "failed";
  const failed = job.data?.status === "failed";
  const queued = job.data?.status === "queued";

  return (
    <div className="grid gap-8 lg:grid-cols-[1.1fr_0.9fr]">
      <section>
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent">Chess Helper</p>
        <h1 className="mt-3 text-4xl font-bold tracking-tight sm:text-5xl">
          Find the patterns behind your rating.
        </h1>
        <p className="mt-4 max-w-xl text-ink-muted">
          Sync your recent Chess.com games. Stockfish measures every move, deterministic detectors
          tag recurring mistakes, and tailored drills are built from the positions you actually
          misplayed.
        </p>

        <form
          className="card mt-8"
          onSubmit={(event) => {
            event.preventDefault();
            start(username);
          }}
        >
          <label htmlFor="username" className="text-sm font-medium">
            Chess.com username
          </label>
          <div className="mt-2 flex flex-col gap-2 sm:flex-row">
            <input
              id="username"
              name="username"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              placeholder="e.g. hikaru"
              className="w-full rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm outline-none placeholder:text-ink-muted"
            />
            <button
              type="submit"
              className="btn-primary shrink-0"
              disabled={sync.isPending || running}
            >
              {sync.isPending || running ? "Syncing…" : "Sync games"}
            </button>
          </div>
          <p className="mt-2 text-xs text-ink-muted">
            We fetch public games only. Analysis runs on our engine; the coach never invents moves.
          </p>
          <button
            type="button"
            className="btn-secondary mt-3 text-xs"
            onClick={() => {
              setUsername("demo");
              start("demo");
            }}
          >
            Try the demo account
          </button>
        </form>

        {errorMessage ? (
          <div className="mt-4">
            <ErrorBanner message={errorMessage} onRetry={() => start(username)} />
          </div>
        ) : null}
      </section>

      <section className="card self-start">
        <h2 className="text-lg font-semibold">Sync progress</h2>
        {jobId === null ? (
          <div className="mt-4 space-y-3 text-sm text-ink-muted">
            <p>Nothing running yet. Enter a username to start.</p>
            <ol className="space-y-2">
              {["Fetch games", "Run Stockfish", "Tag mistakes", "Score skills", "Build drills"].map(
                (step, index) => (
                  <li key={step} className="flex items-center gap-2">
                    <span className="grid h-6 w-6 place-items-center rounded-full border border-white/15 text-xs">
                      {index + 1}
                    </span>
                    {step}
                  </li>
                ),
              )}
            </ol>
          </div>
        ) : (
          <div className="mt-4 space-y-4">
            <ProgressStepper stage={job.data?.stage} progress={job.data?.progress ?? 0} />
            <p className="text-sm text-ink-muted">
              {failed
                ? "The job failed."
                : job.data?.status === "done"
                  ? "Done — opening your dashboard."
                  : queued
                    ? "Queued — waiting for the background worker to pick it up."
                    : `Working: ${job.data?.stage ?? "starting"}`}
            </p>
            {queued ? (
              <p className="rounded-xl border border-warning/40 bg-warning/10 p-3 text-xs text-warning">
                If this stays queued, start the worker in a second terminal with{" "}
                <code className="font-semibold">make worker</code>.
              </p>
            ) : null}
            {failed ? <ErrorBanner message={job.data?.error ?? "The sync job failed."} /> : null}
            {job.data?.error && !failed ? (
              <details className="text-xs text-ink-muted">
                <summary className="cursor-pointer">Warnings</summary>
                <pre className="mt-2 whitespace-pre-wrap">{job.data.error}</pre>
              </details>
            ) : null}
          </div>
        )}
      </section>
    </div>
  );
}
