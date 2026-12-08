export function TagChip({ tag, title }: { tag: string; title?: string }) {
  return (
    <span className="chip" title={title ?? tag}>
      {tag.replaceAll("_", " ")}
    </span>
  );
}
