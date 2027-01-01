import assert from 'node:assert/strict'
import { test } from 'node:test'

import { getCourse } from '../../src/navi/api.ts'

test('getCourse includes dept query parameter for multi-university environments', async () => {
  const originalFetch = globalThis.fetch
  const requestedUrls: string[] = []

  globalThis.fetch = (async (input: URL | RequestInfo) => {
    requestedUrls.push(String(input))
    return new Response(
      JSON.stringify({
        syllabus_id: '400201',
        course_code: '2331016800',
        name: 'Oral Communication I',
        subtitle: null,
        group_id: 'G_Basic1_Req_1Y',
        year_min: 1,
        year_max: 1,
        year_range: '1年次',
        term: '春',
        term_raw: '前期(春)',
        slots: ['月1'],
        slot_note: null,
        credits: 2.0,
        faculties: ['グローバル・メディア・スタディーズ学部'],
        teacher: '高 媛',
        lead: '',
        kind: 'required',
        detail_url: null,
        academic_year: 2026,
        description: null,
        objectives: null,
        schedule: [],
        work_outside_class: null,
        grading_policy: null,
        evaluation_criteria: null,
        textbooks: [],
        textbook_notes: null,
        references: [],
        notes: null,
        instructors: [],
        language: null,
        teaching_type: null,
        bulletin: null,
        source: 'postgres',
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    )
  }) as typeof fetch

  try {
    const controller = new AbortController()
    await getCourse('400201', 'komazawa-gms-2026', controller.signal)
    assert.equal(requestedUrls.length, 1)
    assert.ok(requestedUrls[0].includes('/courses/400201?dept=komazawa-gms-2026'), `unexpected URL: ${requestedUrls[0]}`)
  } finally {
    globalThis.fetch = originalFetch
  }
})
