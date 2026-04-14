import { NavLink, useLocation } from 'react-router-dom'

export default function Header() {
  const location = useLocation()

  return (
    <header className="header">
      <div className="header-brand">
        <div className="header-logo">ST</div>
        <h1>see-through<span>소방관 대시보드</span></h1>
      </div>
      <nav className="nav-pills" aria-label="대시보드 보기 전환">
        <NavLink
          to="/"
          className={({ isActive }) => `nav-pill${isActive ? ' active' : ''}`}
          end
        >
          평시
        </NavLink>
        <NavLink
          to="/disaster"
          className={({ isActive }) => `nav-pill${isActive ? ' active' : ''}`}
        >
          재난
        </NavLink>
        <NavLink
          to="/drill"
          className={({ isActive }) =>
            `nav-pill${isActive || location.pathname.startsWith('/drill') ? ' active' : ''}`
          }
        >
          방 상세
        </NavLink>
      </nav>
    </header>
  )
}
