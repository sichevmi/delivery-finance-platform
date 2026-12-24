import { ArrowLeftRight, LogOut, PieChart, Tags, Wallet } from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../store/auth";

const NAV_ITEMS = [
  { to: "/accounting/transactions", label: "Операции", Icon: ArrowLeftRight },
  { to: "/accounting/reports", label: "Отчёты", Icon: PieChart },
  { to: "/accounting/categories", label: "Категории", Icon: Tags },
  { to: "/accounting/accounts", label: "Счета", Icon: Wallet },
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
          {NAV_ITEMS.map(({ to, label, Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) => `nav-link${isActive ? " nav-link--active" : ""}`}
            >
              <Icon size={16} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>
        <button type="button" className="btn btn--ghost btn--with-icon" onClick={handleLogout}>
          <LogOut size={16} aria-hidden="true" />
          Выйти
        </button>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
