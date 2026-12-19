export default function ConfidenceMeter({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const word = value >= 0.8 ? "High" : value >= 0.5 ? "Medium" : "Low";
  return (
    <div className="flex items-center gap-2 text-sm">
      <span className="text-muted">Confidence</span>
      <div className="h-2 w-24 rounded-sm bg-line" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label="Model confidence">
        <div className="h-2 rounded-sm bg-ink" style={{ width: `${pct}%` }} />
      </div>
      <span>{word} ({pct}%)</span>
    </div>
  );
}
