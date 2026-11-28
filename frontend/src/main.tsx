import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, NavLink, Route, Routes } from 'react-router-dom'
import { RoleProvider, useRole } from './context/RoleContext'
import { AskScreen } from './screens/AskScreen'
import { LibraryScreen } from './screens/LibraryScreen'
import { DocDetailScreen } from './screens/DocDetailScreen'
import { GraphScreen } from './screens/GraphScreen'
import { EvalScreen } from './screens/EvalScreen'
import { AdminScreen } from './screens/AdminScreen'
import { RoleSwitcher } from './components/RoleSwitcher'
import './index.css'

function Header() {
  const { viewerRole, setViewerRole } = useRole()
  return (
    <header>
      <nav>
        <NavLink to="/">Ask</NavLink>
        <NavLink to="/library">Library</NavLink>
        <NavLink to="/graph">Graph</NavLink>
        <NavLink to="/eval">Eval</NavLink>
        <NavLink to="/admin">Admin</NavLink>
      </nav>
      <RoleSwitcher role={viewerRole} onChange={setViewerRole} />
    </header>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <RoleProvider>
        <Header />
        <main>
          <Routes>
            <Route path="/" element={<AskScreen />} />
            <Route path="/library" element={<LibraryScreen />} />
            <Route path="/documents/:docId" element={<DocDetailScreen />} />
            <Route path="/graph" element={<GraphScreen />} />
            <Route path="/eval" element={<EvalScreen />} />
            <Route path="/admin" element={<AdminScreen />} />
          </Routes>
        </main>
      </RoleProvider>
    </BrowserRouter>
  </StrictMode>,
)
