import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import NewProject from './pages/NewProject'
import Research from './pages/Research'
import Script from './pages/Script'
import Scenes from './pages/Scenes'
import Voice from './pages/Voice'
import Visuals from './pages/Visuals'
import Animation from './pages/Animation'
import Automation from './pages/Automation'
import Music from './pages/Music'
import Editor from './pages/Editor'
import SubtitlesPage from './pages/Subtitles'
import Thumbnail from './pages/Thumbnail'
import Seo from './pages/Seo'
import Publishing from './pages/Publishing'
import History from './pages/History'
import Settings from './pages/Settings'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="new" element={<NewProject />} />
        <Route path="research" element={<Research />} />
        <Route path="script" element={<Script />} />
        <Route path="scenes" element={<Scenes />} />
        <Route path="voice" element={<Voice />} />
        <Route path="visuals" element={<Visuals />} />
        <Route path="animation" element={<Animation />} />
        <Route path="automation" element={<Automation />} />
        <Route path="music" element={<Music />} />
        <Route path="editor" element={<Editor />} />
        <Route path="subtitles" element={<SubtitlesPage />} />
        <Route path="thumbnail" element={<Thumbnail />} />
        <Route path="seo" element={<Seo />} />
        <Route path="publishing" element={<Publishing />} />
        <Route path="history" element={<History />} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
