import {
  ArrowLeftRight,
  Landmark,
  LayoutDashboard,
  LogOut,
  Menu,
  PieChart,
  Plus,
  Tags,
  Wallet,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import ThemeToggle from "@/components/ThemeToggle";
import { cn } from "@/lib/utils";
import { useAuth } from "../store/auth";

const NAV_ITEMS = [
  { to: "/accounting/dashboard", label: "Дашборд", Icon: LayoutDashboard },
  { to: "/accounting/transactions", label: "Операции", Icon: ArrowLeftRight },
  { to: "/accounting/reports", label: "Отчёты", Icon: PieChart },
  { to: "/accounting/accounts", label: "Счета", Icon: Wallet },
  { to: "/accounting/categories", label: "Категории", Icon: Tags },
];

/**
 * Каркас защищённой части приложения: сайдбар + контент.
 * Десктоп (lg+): сайдбар 256px, «липкий» при скролле.
 * Мобильные: сайдбар — off-canvas drawer (закрывается по Esc, клику по фону или пункту меню).
 * Стили — Tailwind/shadcn (см. web/src/index.css); легаси-классы styles.css не используются.
 */
export default function Layout() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (!menuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [menuOpen]);

  const closeMenu = () => setMenuOpen(false);

  const handleLogout = async () => {
    closeMenu();
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="flex min-h-screen bg-background font-sans text-foreground">
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 shrink-0 flex-col border-r bg-card transition-transform duration-200 lg:sticky lg:top-0 lg:z-auto lg:h-screen lg:translate-x-0",
          menuOpen ? "translate-x-0 shadow-xl" : "-translate-x-full",
        )}
      >
        <Link
          to="/accounting/dashboard"
          onClick={closeMenu}
          className="flex items-center gap-2.5 px-5 pb-5 pt-6 text-foreground"
        >
          <span className="flex h-9 w-9 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Landmark size={18} aria-hidden="true" />
          </span>
          <span className="text-[15px] font-semibold tracking-tight">Домфинансы</span>
        </Link>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3" aria-label="Основная навигация">
          {NAV_ITEMS.map(({ to, label, Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={closeMenu}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "text-muted-foreground hover:bg-accent hover:text-foreground",
                )
              }
            >
              <Icon size={18} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto space-y-2 border-t px-3 py-4">
          <ThemeToggle className="w-full" />
          <Button asChild className="w-full">
            <Link to="/accounting/transactions" onClick={closeMenu}>
              <Plus aria-hidden="true" />
              Добавить операцию
            </Link>
          </Button>
          <Button
            type="button"
            variant="ghost"
            className="w-full justify-start text-muted-foreground"
            onClick={() => void handleLogout()}
          >
            <LogOut aria-hidden="true" />
            Выйти
          </Button>
        </div>
      </aside>

      {menuOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/50 dark:bg-black/70 lg:hidden"
          onClick={closeMenu}
          aria-hidden="true"
        />
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-2 border-b bg-background/85 px-3 backdrop-blur lg:hidden">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Открыть меню"
            onClick={() => setMenuOpen(true)}
          >
            <Menu aria-hidden="true" />
          </Button>
          <span className="flex items-center gap-2 text-sm font-semibold">
            <Landmark size={16} aria-hidden="true" />
            Домфинансы
          </span>
          <ThemeToggle compact className="ml-auto" />
        </header>

        <main className="mx-auto w-full max-w-[1280px] flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
