import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { DepartmentSummary } from '../../navi/apiTypes'
import { deptBasePath } from '../../navi/deptPath'
import Icon from './Icon'
import PageFrame from './PageFrame'

interface DepartmentScreenProps {
  /** データのある学科の一覧（API の D1） */
  departments: DepartmentSummary[]
  onChoose: (id: string) => void
}

/**
 * 大学選択 → 学部選択 → 学科選択の 3 段階階層セレクタ（W7）。
 * 学科が決まる前にも表示するため、共有状態（useNavi）には依存しない。
 */
export default function DepartmentScreen({ departments, onChoose }: DepartmentScreenProps) {
  const navigate = useNavigate()
  const [selectedUniv, setSelectedUniv] = useState<string | null>(null)
  const [selectedFaculty, setSelectedFaculty] = useState<string | null>(null)

  const universities = useMemo(() => {
    const map = new Map<string, { code: string; name: string; count: number }>()
    for (const d of departments) {
      const code = d.university_code ?? d.id.split('-')[0]
      const prev = map.get(code)
      if (prev) prev.count += 1
      else map.set(code, { code, name: d.university, count: 1 })
    }
    return [...map.values()]
  }, [departments])

  const faculties = useMemo(() => {
    if (selectedUniv === null) return []
    const map = new Map<string, { name: string; count: number }>()
    for (const d of departments) {
      const code = d.university_code ?? d.id.split('-')[0]
      if (code !== selectedUniv) continue
      const prev = map.get(d.faculty)
      if (prev) prev.count += 1
      else map.set(d.faculty, { name: d.faculty, count: 1 })
    }
    return [...map.values()]
  }, [departments, selectedUniv])

  const visibleDepartments = useMemo(() => {
    if (selectedUniv === null || selectedFaculty === null) return []
    return departments.filter((d) => {
      const code = d.university_code ?? d.id.split('-')[0]
      return code === selectedUniv && d.faculty === selectedFaculty
    })
  }, [departments, selectedUniv, selectedFaculty])

  const selectedUnivName = universities.find((u) => u.code === selectedUniv)?.name ?? selectedUniv

  return (
    <PageFrame>
      {selectedUniv === null && (
        <>
          <h1 className="title">大学を選んでください</h1>
          <ul className="dept-list">
            {universities.map((u) => (
              <li key={u.code}>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedUniv(u.code)
                    setSelectedFaculty(null)
                  }}
                >
                  <span>
                    <span className="sub">{u.count}学科</span>
                    {u.name}
                  </span>
                  <Icon name="next" />
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      {selectedUniv !== null && selectedFaculty === null && (
        <>
          <h1 className="title">学部を選んでください</h1>
          <p className="foot">
            <button
              type="button"
              onClick={() => {
                setSelectedUniv(null)
                setSelectedFaculty(null)
              }}
            >
              ← 大学選択に戻る（{selectedUnivName}）
            </button>
          </p>
          <ul className="dept-list">
            {faculties.map((f) => (
              <li key={f.name}>
                <button type="button" onClick={() => setSelectedFaculty(f.name)}>
                  <span>
                    <span className="sub">{f.count}学科</span>
                    {f.name}
                  </span>
                  <Icon name="next" />
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      {selectedUniv !== null && selectedFaculty !== null && (
        <>
          <h1 className="title">学科を選んでください</h1>
          <p className="foot">
            <button type="button" onClick={() => setSelectedFaculty(null)}>
              ← 学部選択に戻る（{selectedUnivName} / {selectedFaculty}）
            </button>
          </p>
          <ul className="dept-list">
            {visibleDepartments.map((d) => {
              const univCode = d.university_code ?? d.id.split('-')[0]
              const href = deptBasePath(univCode, d.id)
              return (
                <li key={d.id}>
                  <a
                    href={href}
                    onClick={(e) => {
                      e.preventDefault()
                      onChoose(d.id)
                      navigate(href)
                    }}
                  >
                    <span>
                      <span className="sub">
                        {d.university} {d.faculty}（{d.syllabus_year}年度データ）
                      </span>
                      {d.name}
                    </span>
                    <Icon name="next" />
                  </a>
                </li>
              )
            })}
          </ul>
        </>
      )}

      <p className="foot">一覧に無い大学・学部・学科は、まだデータがありません。</p>
    </PageFrame>
  )
}
