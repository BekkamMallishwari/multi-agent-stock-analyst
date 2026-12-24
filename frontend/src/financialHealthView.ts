export type TrendView = { availability: string; trends: Array<{ metric: string; classification: string; periods: string[]; values: number[]; limitations: string[] }>; gaps: string[]; insufficient: boolean }

export function normalizeTrendView(value: unknown): TrendView {
  if (!value || typeof value !== 'object') return { availability: 'unavailable', trends: [], gaps: [], insufficient: true }
  const source = value as Record<string, unknown>
  const raw = Array.isArray(source.trends) ? source.trends : []
  const trends = raw.filter(item => item && typeof item === 'object').map(item => {
    const row = item as Record<string, unknown>
    return { metric: typeof row.metric === 'string' ? row.metric : 'Unavailable metric', classification: typeof row.classification === 'string' ? row.classification : 'Unavailable', periods: Array.isArray(row.periods) ? row.periods.filter((x): x is string => typeof x === 'string') : [], values: Array.isArray(row.values) ? row.values.filter((x): x is number => typeof x === 'number' && Number.isFinite(x)) : [], limitations: Array.isArray(row.limitations) ? row.limitations.filter((x): x is string => typeof x === 'string') : ['Historical evidence limitations unavailable.'] }
  })
  return { availability: source.availability === 'available' || source.availability === 'partial' ? source.availability : 'unavailable', trends, gaps: Array.isArray(source.missing_period_gaps) ? source.missing_period_gaps.filter((x): x is string => typeof x === 'string') : [], insufficient: trends.length === 0 }
}
