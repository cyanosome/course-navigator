import assert from 'node:assert/strict'
import { test } from 'node:test'
import { historyHref } from '../src/navi/history.ts'
import { courseHref, DIAGNOSE_AI_HREF, DIAGNOSE_HREF, groupHref, listHref, TIMETABLE_HREF } from '../src/navi/state.ts'

test('Course Navigator の標準 URL はルート（/）基準で生成され、/navi を含まない', () => {
  assert.equal(listHref('default'), '/')
  assert.equal(listHref('ai'), '/?dir=ai')
  assert.equal(courseHref('C101', { kind: 'none' }), '/course/C101')
  assert.equal(groupHref('G_1', { kind: 'none' }), '/group/G_1')
  assert.equal(historyHref({ year: 1, half: '春' }), '/history?term=1-%E6%98%A5')
  assert.equal(TIMETABLE_HREF, '/timetable')
  assert.equal(DIAGNOSE_HREF, '/diagnose')
  assert.equal(DIAGNOSE_AI_HREF, '/diagnose/ai')
})
