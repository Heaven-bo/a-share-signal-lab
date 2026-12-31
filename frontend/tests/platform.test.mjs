import { test } from 'node:test'
import assert from 'node:assert/strict'
import { route, routes } from '../src/app/routes.ts'
import { candidates } from '../src/lib/symbols.ts'
import { recent, remember, clearRecent } from '../src/lib/recent.ts'
import { request } from '../src/lib/http.ts'

test('legacy links preserve all screens and supported drill-downs', () => {
  assert.equal(Object.keys(routes).length, 16)
  for (const page of [
    ...Object.keys(routes),
    'chart/600183',
    'test/600183',
    'research/600183',
    'study/low',
    'study/early',
    'study/down',
  ]) {
    assert.equal(route('#' + page), page)
  }
  for (const bad of ['#chart/abc', '#constructor', '#research/12345', '#study/other', ''])
    assert.equal(route(bad), 'overview')
})
test('stock search normalizes full-width input, orders matches and caps results', () => {
  const rows = [
    { code: '600999', name: '生益样本' },
    { code: '600183', name: '生益科技' },
  ]
  assert.equal(candidates(rows, '６００１８')[0].code, '600183')
  assert.equal(candidates(rows, ' 生 益 科 技 ')[0].code, '600183')
  assert.equal(candidates(rows, '生益').length, 2)
  assert.equal(candidates(rows, '').length, 0)
  assert.equal(candidates(Array(30).fill(rows[0]), '600').length, 10)
})
test('HTTP client preserves error detail, trace id and action header', async (t) => {
  const fetch = t.mock.method(
    globalThis,
    'fetch',
    async () =>
      new Response(JSON.stringify({ detail: '业务错误' }), {
        status: 409,
        headers: { 'X-Request-ID': 'abcd1234-xyz' },
      }),
  )
  await assert.rejects(request('/api/v1/example', { method: 'POST' }), /业务错误.*abcd1234/)
  assert.equal(fetch.mock.calls[0].arguments[1].headers.get('X-Radar'), '1')
})

test('recent stock list is local, deduplicated, capped and clearable', () => {
  let value = 'invalid'
  const before = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: () => value,
      setItem: (_, v) => {
        value = v
      },
      removeItem: () => {
        value = null
      },
    },
  })
  try {
    assert.deepEqual(recent(), [])
    for (let i = 0; i < 8; i++) remember('60000' + i)
    remember('600003', { code: '600003', name: '样本', industry: null })
    remember('600003')
    remember('abc')
    assert.equal(recent()[0].name, '样本')
    assert.deepEqual(
      recent().map((x) => x.code),
      ['600003', '600007', '600006', '600005', '600004', '600002'],
    )
    clearRecent()
    assert.deepEqual(recent(), [])
  } finally {
    if (before) Object.defineProperty(globalThis, 'localStorage', before)
    else delete globalThis.localStorage
  }
})
