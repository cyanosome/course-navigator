import { BrowserRouter, Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom'
import NaviApp from './components/navi/NaviApp'
import './App.css'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* 旧 /navi/* パスからの互換リダイレクト */}
        <Route path="/navi/*" element={<LegacyNaviRedirect />} />
        {/* 調査カードの短縮 URL（/s/<トークン>）は /study/s/<トークン> へ */}
        <Route path="/s/:token" element={<StudyLinkRedirect />} />
        {/* Course Navigator 本体をルート（/）に配置 */}
        <Route path="/*" element={<NaviApp />} />
      </Routes>
    </BrowserRouter>
  )
}

function LegacyNaviRedirect() {
  const location = useLocation()
  const rest = location.pathname.replace(/^\/navi\/?/, '')
  const target = rest === '' ? '/' : `/${rest}`
  return <Navigate to={`${target}${location.search}`} replace />
}

function StudyLinkRedirect() {
  const { token = '' } = useParams()
  return <Navigate to={`/study/s/${encodeURIComponent(token)}`} replace />
}

export default App
