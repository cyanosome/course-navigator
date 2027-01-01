/** URL helpers for /:univ/:dept/... routing (no year in URL, no legacy redirects). */

export function deptBasePath(universityCode: string, deptId: string): string {
  return `/${encodeURIComponent(universityCode)}/${encodeURIComponent(deptId)}`
}

export function deptCoursePath(universityCode: string, deptId: string, syllabusId: string): string {
  return `${deptBasePath(universityCode, deptId)}/course/${encodeURIComponent(syllabusId)}`
}

export function deptTimetablePath(universityCode: string, deptId: string): string {
  return `${deptBasePath(universityCode, deptId)}/timetable`
}
