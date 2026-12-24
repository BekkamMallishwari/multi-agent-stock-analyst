import assert from 'node:assert/strict'
import test from 'node:test'
import { normalizeTrendView } from '../src/financialHealthView.ts'

test('normalizes available improving, deteriorating, stable trends and gaps', () => {
  const view = normalizeTrendView({ availability: 'available', trends: [{ metric: 'Revenue', classification: 'Improving', periods: ['2022'], values: [1] }, { metric: 'Income', classification: 'Deteriorating' }, { metric: 'EPS', classification: 'Stable' }], missing_period_gaps: ['gap'] })
  assert.equal(view.trends[0].classification, 'Improving'); assert.equal(view.trends[1].classification, 'Deteriorating'); assert.equal(view.trends[2].classification, 'Stable'); assert.deepEqual(view.gaps, ['gap'])
})

test('handles legacy, null, malformed, and insufficient trend data without zero fabrication', () => {
  for (const value of [null, undefined, {}, { trends: [] }, { trends: [{ metric: 4, values: ['bad', null] }] }]) { const view = normalizeTrendView(value); assert.equal(view.insufficient, value && typeof value === 'object' && Array.isArray((value as { trends?: unknown[] }).trends) && (value as { trends: unknown[] }).trends.length > 0 ? false : true); assert.ok(!view.trends.some(item => item.values.includes(0))) }
})
