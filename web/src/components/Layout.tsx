import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../store/auth";

const NAV_ITEMS = [
  { to: "/accounting/transactions", label: "Операции" },
  { to: "/accounting/reports", label: "Отчёты" },
  { to: "/accounting/categories", label: "Категории" },
  { to: "/accounting/accounts", label: "Счета" },
];

export default function Layout() {
  const { logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-brand">FinFlow · Домашняя бухгалтерия</div>
        <nav className="app-nav">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `nav-link${isActive ? " nav-link--active" : ""}`}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <button type="button" className="btn btn--ghost" onClick={handleLogout}>
          Выйти
        </button>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
