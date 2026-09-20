import { useMemo, useState } from 'react';

export interface SeriesPoint {
  label: string;
  actual?: number | null;
  yhat?: number | null;
  yhatLower?: number | null;
  yhatUpper?: number | null;
  baseline?: number | null;
}

export function ForecastLineChart({
  data,
  height = 240,
  showInterval = true,
  showBaseline = true,
  modelLabel = 'Prophet Forecast',
}: {
  data: SeriesPoint[];
  height?: number;
  showInterval?: boolean;
  showBaseline?: boolean;
  modelLabel?: string;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const width = 760;
  const pad = { top: 18, right: 20, bottom: 32, left: 48 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const { maxVal, ticks } = useMemo(() => {
    const vals: number[] = [];
    for (const d of data) {
      if (d.actual != null) vals.push(d.actual);
      if (d.yhat != null) vals.push(d.yhat);
      if (showInterval && d.yhatUpper != null) vals.push(d.yhatUpper);
      if (showBaseline && d.baseline != null) vals.push(d.baseline);
    }
    const rawMax = Math.max(10, ...vals);
    const niceMax = Math.ceil(rawMax * 1.12);
    return {
      maxVal: niceMax,
      ticks: [0, 0.25, 0.5, 0.75, 1].map(f => Math.round(niceMax * f)),
    };
  }, [data, showInterval, showBaseline]);

  if (!data.length) {
    return <div className="empty-state">No time-series points available yet.</div>;
  }

  const xAt = (i: number) => pad.left + (data.length <= 1 ? innerW / 2 : (i / (data.length - 1)) * innerW);
  const yAt = (v: number) => pad.top + innerH - (Math.max(0, v) / maxVal) * innerH;

  const buildPath = (getter: (d: SeriesPoint) => number | null | undefined) => {
    let dStr = '';
    let penDown = false;
    data.forEach((pt, i) => {
      const val = getter(pt);
      if (val == null) {
        penDown = false;
        return;
      }
      const cmd = penDown ? 'L' : 'M';
      dStr += `${cmd}${xAt(i).toFixed(1)},${yAt(val).toFixed(1)} `;
      penDown = true;
    });
    return dStr.trim();
  };

  // Confidence band polygon
  const bandPoints = useMemo(() => {
    if (!showInterval) return '';
    const upperPts: string[] = [];
    const lowerPts: string[] = [];
    data.forEach((pt, i) => {
      if (pt.yhatUpper != null && pt.yhatLower != null) {
        upperPts.push(`${xAt(i).toFixed(1)},${yAt(pt.yhatUpper).toFixed(1)}`);
        lowerPts.unshift(`${xAt(i).toFixed(1)},${yAt(pt.yhatLower).toFixed(1)}`);
      }
    });
    if (upperPts.length < 2) return '';
    return [...upperPts, ...lowerPts].join(' ');
  }, [data, showInterval, maxVal]);

  const actualPath = buildPath(d => d.actual);
  const yhatPath = buildPath(d => d.yhat);
  const baselinePath = showBaseline ? buildPath(d => d.baseline) : '';
  const hovered = hoverIdx != null ? data[hoverIdx] : null;

  return (
    <div style={{ position: 'relative', width: '100%' }}>
      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
        {ticks.map(t => (
          <g key={t}>
            <line
              x1={pad.left}
              x2={width - pad.right}
              y1={yAt(t)}
              y2={yAt(t)}
              stroke="#24323b"
              strokeDasharray="3 3"
            />
            <text x={pad.left - 8} y={yAt(t) + 3} textAnchor="end" fill="#8fa2ad" fontSize="10">
              {t}
            </text>
          </g>
        ))}

        {bandPoints && <polygon points={bandPoints} fill="#ffb43c22" />}
        {baselinePath && (
          <path d={baselinePath} fill="none" stroke="#60a5fa" strokeWidth="1.6" strokeDasharray="4 4" />
        )}
        {actualPath && <path d={actualPath} fill="none" stroke="#4ade80" strokeWidth="2" />}
        {yhatPath && <path d={yhatPath} fill="none" stroke="#ffb43c" strokeWidth="2.2" />}

        {/* X-axis sparse labels */}
        {data.map((pt, i) => {
          const step = Math.max(1, Math.floor(data.length / 6));
          if (i % step !== 0 && i !== data.length - 1) return null;
          return (
            <text
              key={`${pt.label}-${i}`}
              x={xAt(i)}
              y={height - 10}
              textAnchor="middle"
              fill="#8fa2ad"
              fontSize="10"
            >
              {pt.label.slice(5)}
            </text>
          );
        })}

        {hoverIdx != null && (
          <line
            x1={xAt(hoverIdx)}
            x2={xAt(hoverIdx)}
            y1={pad.top}
            y2={pad.top + innerH}
            stroke="#ffb43c88"
            strokeWidth="1"
          />
        )}

        {/* Invisible hover targets */}
        {data.map((_, i) => (
          <rect
            key={i}
            x={xAt(i) - innerW / Math.max(1, data.length) / 2}
            y={pad.top}
            width={Math.max(4, innerW / Math.max(1, data.length))}
            height={innerH}
            fill="transparent"
            onMouseEnter={() => setHoverIdx(i)}
            onMouseLeave={() => setHoverIdx(null)}
          />
        ))}
      </svg>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 11, color: '#8fa2ad', marginTop: 4, flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap' }}>
          <span style={{ color: '#4ade80' }}>● Actual</span>
          <span style={{ color: '#ffb43c' }}>● {modelLabel}</span>
          {showInterval && <span style={{ color: '#d4a353' }}>■ 80% Uncertainty Band</span>}
          {showBaseline && <span style={{ color: '#60a5fa' }}>-- Moving-Avg Baseline</span>}
        </div>
        {hovered && (
          <span style={{ color: '#e2e8ec', fontVariantNumeric: 'tabular-nums' }}>
            {hovered.label}
            {hovered.actual != null ? ` · Actual: ${hovered.actual}` : ''}
            {hovered.yhat != null ? ` · Forecast: ${hovered.yhat}` : ''}
            {hovered.baseline != null ? ` · Baseline: ${hovered.baseline}` : ''}
          </span>
        )}
      </div>
    </div>
  );
}

interface CashflowPoint {
  date: string;
  actual_spend: number;
  committed: number;
  revenue: number;
}

export function FinanceCashflowChart({
  series,
  currency = '$',
  height = 220,
}: {
  series: CashflowPoint[];
  currency?: string;
  height?: number;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  if (!series || series.length === 0) {
    return (
      <div className="muted" style={{ padding: 24, textAlign: 'center', fontSize: 12 }}>
        No cashflow ledger entries recorded in this window yet.
      </div>
    );
  }

  const width = 660;
  const pad = { top: 14, right: 16, bottom: 26, left: 54 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const maxVal = Math.max(
    100,
    ...series.map((d) => Math.max(d.actual_spend + d.committed, d.revenue))
  );
  const slotW = innerW / Math.max(1, series.length);
  const barW = Math.max(5, Math.min(18, slotW * 0.56));
  const xAt = (i: number) => pad.left + slotW * i + slotW / 2;
  const yAt = (v: number) => pad.top + innerH - (v / maxVal) * innerH;
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const revPath = series
    .map((d, i) => `${i === 0 ? 'M' : 'L'} ${xAt(i).toFixed(1)} ${yAt(d.revenue).toFixed(1)}`)
    .join(' ');
  const hovered = hoverIdx !== null ? series[hoverIdx] : null;
  const fmtMoney = (v: number) => `${currency}${Math.round(v).toLocaleString()}`;

  return (
    <div style={{ width: '100%' }}>
      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
        {ticks.map((t, i) => {
          const v = maxVal * t;
          const y = yAt(v);
          return (
            <g key={i}>
              <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="#1d2b33" strokeWidth="1" />
              <text x={pad.left - 8} y={y + 3} textAnchor="end" fontSize="10" fill="#708592">
                {v >= 1000 ? `${currency}${(v / 1000).toFixed(1)}k` : fmtMoney(v)}
              </text>
            </g>
          );
        })}

        {series.map((d, i) => {
          const cx = xAt(i);
          const actualH = Math.max(0, (d.actual_spend / maxVal) * innerH);
          const committedH = Math.max(0, (d.committed / maxVal) * innerH);
          const actualY = pad.top + innerH - actualH;
          const committedY = actualY - committedH;
          const isHover = hoverIdx === i;
          const showLabel =
            series.length <= 10 || i === 0 || i === series.length - 1 || i % Math.ceil(series.length / 6) === 0;
          return (
            <g key={d.date}>
              {isHover && (
                <rect
                  x={cx - slotW / 2}
                  y={pad.top}
                  width={slotW}
                  height={innerH}
                  fill="rgba(255, 180, 60, 0.06)"
                />
              )}
              {d.actual_spend > 0 && (
                <rect
                  x={cx - barW / 2}
                  y={actualY}
                  width={barW}
                  height={actualH}
                  rx="2"
                  fill={isHover ? '#fbbf24' : '#f59e0b'}
                />
              )}
              {d.committed > 0 && (
                <rect
                  x={cx - barW / 2}
                  y={committedY}
                  width={barW}
                  height={committedH}
                  rx="2"
                  fill={isHover ? '#60a5fa' : '#3b82f6'}
                  opacity="0.88"
                />
              )}
              {showLabel && (
                <text x={cx} y={height - 7} textAnchor="middle" fontSize="9.5" fill="#708592">
                  {d.date.slice(5)}
                </text>
              )}
            </g>
          );
        })}

        <path d={revPath} fill="none" stroke="#4ade80" strokeWidth="2" />
        {series.map((d, i) => (
          <circle
            key={`rev-${d.date}`}
            cx={xAt(i)}
            cy={yAt(d.revenue)}
            r={hoverIdx === i ? 4 : 2.3}
            fill="#4ade80"
          />
        ))}

        {series.map((d, i) => (
          <rect
            key={`hit-${d.date}`}
            x={xAt(i) - slotW / 2}
            y={pad.top}
            width={Math.max(4, slotW)}
            height={innerH}
            fill="transparent"
            onMouseEnter={() => setHoverIdx(i)}
            onMouseLeave={() => setHoverIdx(null)}
          />
        ))}
      </svg>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 11, color: '#8fa2ad', marginTop: 6, flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap' }}>
          <span style={{ color: '#f59e0b' }}>■ Settled Expenditure</span>
          <span style={{ color: '#60a5fa' }}>■ Committed Orders</span>
          <span style={{ color: '#4ade80' }}>● Sales Revenue</span>
        </div>
        {hovered && (
          <span style={{ color: '#e2e8ec', fontVariantNumeric: 'tabular-nums' }}>
            {hovered.date} · Settled: {fmtMoney(hovered.actual_spend)} · Committed: {fmtMoney(hovered.committed)} · Revenue: {fmtMoney(hovered.revenue)}
          </span>
        )}
      </div>
    </div>
  );
}

interface AllocationSlice {
  sku: string;
  product_name: string;
  estimated_cost: number;
  expected_profit: number;
  stockout_probability: number;
}

export function BudgetAllocationChart({
  items,
  budgetLimit,
  remainingBudget,
  deferredCost,
  currency = '$',
}: {
  items: AllocationSlice[];
  budgetLimit: number;
  remainingBudget: number;
  deferredCost: number;
  currency?: string;
}) {
  const top = [...items].sort((a, b) => b.estimated_cost - a.estimated_cost).slice(0, 7);
  const safeLimit = Math.max(1, budgetLimit);
  const spentPct = Math.min(100, Math.max(0, ((budgetLimit - remainingBudget) / safeLimit) * 100));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11.5, marginBottom: 4 }}>
          <span className="muted">Allocated Budget Share ({spentPct.toFixed(1)}%)</span>
          <span className="num">
            {currency}{Math.round(budgetLimit - remainingBudget).toLocaleString()} / {currency}{Math.round(budgetLimit).toLocaleString()}
          </span>
        </div>
        <div style={{ height: 10, background: '#111a20', borderRadius: 999, overflow: 'hidden', border: '1px solid #22303a', display: 'flex' }}>
          <div style={{ width: `${spentPct}%`, background: 'linear-gradient(90deg, #ffb43c, #4ade80)' }} />
        </div>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: '#8fa2ad', marginTop: 4 }}>
          <span>Unspent reserve: {currency}{Math.round(remainingBudget).toLocaleString()}</span>
          {deferredCost > 0 && (
            <span style={{ color: '#fbbf24' }}>Deferred excess demand: {currency}{Math.round(deferredCost).toLocaleString()}</span>
          )}
        </div>
      </div>

      {top.length === 0 ? (
        <div className="muted" style={{ fontSize: 12, padding: '8px 0' }}>
          No SKU allocations required within current budget cap.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {top.map((item) => {
            const share = Math.min(100, (item.estimated_cost / safeLimit) * 100);
            const probPct = item.stockout_probability > 1 ? item.stockout_probability : item.stockout_probability * 100;
            const barColor = probPct >= 70 ? '#f87171' : probPct >= 40 ? '#fbbf24' : '#4ade80';
            return (
              <div key={item.sku} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11.5 }}>
                  <span>
                    <strong style={{ color: '#e2e8ec' }}>{item.sku}</strong>{' '}
                    <span className="muted">{item.product_name}</span>
                  </span>
                  <span className="num">
                    {currency}{Math.round(item.estimated_cost).toLocaleString()} ({Math.round(probPct)}% risk)
                  </span>
                </div>
                <div style={{ height: 6, background: '#131d24', borderRadius: 4, overflow: 'hidden' }}>
                  <div style={{ width: `${Math.max(3, share)}%`, height: '100%', background: barColor, borderRadius: 4 }} />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
