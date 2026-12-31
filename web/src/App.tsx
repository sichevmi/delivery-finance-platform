import { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import RequireAuth from "./components/RequireAuth";
import { Toaster } from "@/components/ui/sonner";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import AccountDetailPage from "./pages/accounting/AccountDetailPage";
import AccountsPage from "./pages/accounting/AccountsPage";
import CategoriesPage from "./pages/accounting/CategoriesPage";
import TransactionsPage from "./pages/accounting/TransactionsPage";
import { AuthProvider } from "./store/auth";
import { ThemeProvider } from "./store/theme";

// Дашборд и отчёты используют recharts (~400 kB), поэтому грузим их
// отдельными чанками: основной бандл остаётся лёгким.
const DashboardPage = lazy(() => import("./pages/accounting/DashboardPage"));
const ReportsPage = lazy(() => import("./pages/accounting/ReportsPage"));

/** Заглушка на время загрузки ленивого чанка (recharts-страницы). */
function PageLoader() {
  return (
    <div className="flex min-h-[240px] items-center justify-center text-sm text-muted-foreground">
      Загрузка…
    </div>
  );
}

/**
 * Маршруты приложения.
 * Публичные: /login, /register.
 * Защищённые (RequireAuth): группа /accounting/* — подсистема бухгалтерии.
 * Будущие разделы доставки добавляются отдельной группой роутов рядом.
 */
export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />

            <Route element={<RequireAuth />}>
              <Route element={<Layout />}>
                <Route
                  path="/accounting"
                  element={<Navigate to="/accounting/dashboard" replace />}
                />
                <Route
                  path="/accounting/dashboard"
                  element={
                    <Suspense fallback={<PageLoader />}>
                      <DashboardPage />
                    </Suspense>
                  }
                />
                <Route path="/accounting/transactions" element={<TransactionsPage />} />
                <Route
                  path="/accounting/reports"
                  element={
                    <Suspense fallback={<PageLoader />}>
                      <ReportsPage />
                    </Suspense>
                  }
                />
                <Route path="/accounting/categories" element={<CategoriesPage />} />
                <Route path="/accounting/accounts" element={<AccountsPage />} />
                <Route path="/accounting/accounts/:id" element={<AccountDetailPage />} />
              </Route>
            </Route>

            <Route path="/" element={<Navigate to="/accounting/dashboard" replace />} />
            <Route path="*" element={<Navigate to="/accounting/dashboard" replace />} />
          </Routes>
          <Toaster position="top-right" />
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}
