/**
 * API 契約の差分テスト。frontend が手で写している backend の定数を、backend が書き出した JSON
 * （backend-contract.json。backend/tests/test_api_contract_snapshot.py が作る）と照らす。
 * - ここで落ちたら、frontend の写しを backend に合わせる。JSON は手で直さない（backend の定数が変わったときは、
 *   backend の側のテストが先に落ちる。作り直し方は JSON の _about とそのテストの説明にある）。
 * - 同意書の番号の形は、正規表現の方言が違うので、文字列を比べず、同じ見本を当てた結果で照らす。
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import {
  CLIENT_EVENT_TYPES,
  CONTRACT_VERSION,
  FORM_SERIAL_PATTERN,
  HISTORY_LIMITS,
  PLAN_CONTEXT_LIMITS,
} from '../../src/navi/apiTypes.ts'
import { QUESTION_MAX_CHARS } from '../../src/navi/diagnose.ts'
import { MAX_QUERY_CHARS, MAX_WORDS, PAGE_SIZE } from '../../src/navi/keyword.ts'
import { ASK_TIMEOUT_MS } from '../../src/navi/state.ts'
import { CHECK_DAYS, CHECK_PERIODS } from '../../src/navi/status.ts'

/** backend-contract.json の形（backend の build_contract が書き出すもの） */
interface BackendContract {
  contract_version: string
  form_serial: { pattern: string; samples: { value: string; accepted: boolean }[] }
  plan_context: { summary_max_chars: number; terms_max: number; ids_per_term_max: number; year_max: number }
  history: { completed_max: number; registered_terms_max: number; registered_ids_per_term_max: number }
  assist: { question_max_chars: number; timeout_seconds: number }
  course_search: { max_query_words: number; max_query_chars: number; limit_max: number }
  checkpoint: { days: string[]; periods: number[] }
  client_event_types: string[]
}

const MS_PER_SECOND = 1000
/** 1回の件数の下限（0 以下では1件も読めない） */
const PAGE_SIZE_MIN = 1

const backend = JSON.parse(
  readFileSync(new URL('./backend-contract.json', import.meta.url), 'utf8'),
) as BackendContract

test('約束の版（CONTRACT_VERSION）が backend の api/contract.py と同じ', () => {
  assert.equal(CONTRACT_VERSION, backend.contract_version)
})

test('同意書の番号の形（FORM_SERIAL_PATTERN）が、backend の ConsentIn と同じ見本を同じように通す・断る', () => {
  // g・y が付くと test() が前の位置から探して結果が狂う（ほかの旗も形を変える）
  assert.equal(FORM_SERIAL_PATTERN.flags, '', 'FORM_SERIAL_PATTERN に旗が付いている')
  const { samples } = backend.form_serial
  assert.deepEqual(new Set(samples.map((s) => s.accepted)), new Set([true, false]))
  for (const { value, accepted } of samples) {
    assert.equal(FORM_SERIAL_PATTERN.test(value), accepted, `見本 ${JSON.stringify(value)} の結果が backend と違う`)
  }
})

test('plan_context の上限（PLAN_CONTEXT_LIMITS）が backend の agent/route_options.py と同じ', () => {
  assert.deepEqual(PLAN_CONTEXT_LIMITS, {
    summaryChars: backend.plan_context.summary_max_chars,
    terms: backend.plan_context.terms_max,
    idsPerTerm: backend.plan_context.ids_per_term_max,
    yearMax: backend.plan_context.year_max,
  })
})

test('履修の状況の上限（HISTORY_LIMITS）が backend の schemas/diagnose.py と同じ', () => {
  assert.deepEqual(HISTORY_LIMITS, {
    completed: backend.history.completed_max,
    registeredTerms: backend.history.registered_terms_max,
    registeredIdsPerTerm: backend.history.registered_ids_per_term_max,
  })
})

test('質問の字数の上限（QUESTION_MAX_CHARS）が backend の AssistIn.question と同じ', () => {
  assert.equal(QUESTION_MAX_CHARS, backend.assist.question_max_chars)
})

test('キーワード検索の上限（keyword.ts）が backend の D4 と同じで、1回の件数は1以上・D4 の limit の上限以下', () => {
  assert.equal(MAX_WORDS, backend.course_search.max_query_words)
  assert.equal(MAX_QUERY_CHARS, backend.course_search.max_query_chars)
  assert.ok(PAGE_SIZE >= PAGE_SIZE_MIN, `PAGE_SIZE ${PAGE_SIZE} が ${PAGE_SIZE_MIN} より小さい`)
  assert.ok(PAGE_SIZE <= backend.course_search.limit_max, `PAGE_SIZE ${PAGE_SIZE} が D4 の limit の上限 ${backend.course_search.limit_max} を超える`)
})

test('AI の待ちの上限は、backend の打ち切り（ASSIST_TIMEOUT_SECONDS）が画面（ASK_TIMEOUT_MS）より短い', () => {
  const backendMs = backend.assist.timeout_seconds * MS_PER_SECOND
  assert.ok(backendMs < ASK_TIMEOUT_MS, `backend ${backendMs} ms が画面 ${ASK_TIMEOUT_MS} ms より短くない`)
})

test('チェックの曜日・時限（CHECK_DAYS・CHECK_PERIODS）が backend の診断（slot_avoid）と同じ', () => {
  assert.deepEqual([...CHECK_DAYS], backend.checkpoint.days)
  assert.deepEqual([...CHECK_PERIODS], backend.checkpoint.periods)
})

test('クライアントが送るイベントの種類（CLIENT_EVENT_TYPES）が backend の research/events.py と同じ（並びは問わない）', () => {
  const frontendTypes = new Set<string>(CLIENT_EVENT_TYPES)
  const backendTypes = new Set(backend.client_event_types)
  assert.deepEqual(
    {
      frontendOnly: [...frontendTypes].filter((t) => !backendTypes.has(t)),
      backendOnly: [...backendTypes].filter((t) => !frontendTypes.has(t)),
    },
    { frontendOnly: [], backendOnly: [] },
  )
})
