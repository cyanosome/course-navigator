import assert from 'node:assert/strict'
import { test } from 'node:test'

import { deptBasePath, deptCoursePath, deptTimetablePath } from '../../src/navi/deptPath.ts'
import { scopedKey } from '../../src/navi/storage.ts'

test('dept path helpers build /:univ/:dept/... without year segment', () => {
  assert.equal(deptBasePath('kansai', 'kansai-enechem-2026'), '/kansai/kansai-enechem-2026')
  assert.equal(
    deptCoursePath('komazawa', 'komazawa-gms-2026', '400201'),
    '/komazawa/komazawa-gms-2026/course/400201',
  )
  assert.equal(deptTimetablePath('komazawa', 'komazawa-gms-2026'), '/komazawa/komazawa-gms-2026/timetable')
})

test('scopedKey isolates storage keys per department', () => {
  const k1 = scopedKey('navi.shortlist', 'kansai-enechem-2026')
  const k2 = scopedKey('navi.shortlist', 'komazawa-gms-2026')
  assert.notEqual(k1, k2)
  assert.equal(k1, 'navi.shortlist.kansai-enechem-2026')
  assert.equal(k2, 'navi.shortlist.komazawa-gms-2026')
})
