export default function ScoreRing({ score, size = 140 }: { score: number | null; size?: number }) {
  const r = size / 2 - 10;
  const c = 2 * Math.PI * r;
  const pct = score ?? 0;
  const label = score === null ? "No score yet" : `Compliance score ${score} out of 100`;
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }} role="img" aria-label={label}>
      <svg width={size} height={size} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--color-line)" strokeWidth="10" />
        <circle
          cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--color-accent)" strokeWidth="10"
          strokeDasharray={`${(pct / 100) * c} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      </svg>
      <div className="absolute text-center">
        <div className="text-display font-bold">{score === null ? "–" : Math.round(score)}</div>
        <div className="text-sm text-muted">out of 100</div>
      </div>
    </div>
  );
}
