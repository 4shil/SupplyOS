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

