import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import RequireAuth from "./components/RequireAuth";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import AccountsPage from "./pages/accounting/AccountsPage";
import CategoriesPage from "./pages/accounting/CategoriesPage";
import ReportsPage from "./pages/accounting/ReportsPage";
import TransactionsPage from "./pages/accounting/TransactionsPage";
import { AuthProvider } from "./store/auth";

/**
 * Маршруты приложения.
 * Публичные: /login, /register.
 * Защищённые (RequireAuth): группа /accounting/* — подсистема бухгалтерии.
 * Будущие разделы доставки добавляются отдельной группой роутов рядом.
 */
export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          <Route element={<RequireAuth />}>
            <Route element={<Layout />}>
              <Route path="/accounting" element={<Navigate to="/accounting/transactions" replace />} />
              <Route path="/accounting/transactions" element={<TransactionsPage />} />
              <Route path="/accounting/reports" element={<ReportsPage />} />
              <Route path="/accounting/categories" element={<CategoriesPage />} />
              <Route path="/accounting/accounts" element={<AccountsPage />} />
            </Route>
          </Route>

          <Route path="/" element={<Navigate to="/accounting/transactions" replace />} />
          <Route path="*" element={<Navigate to="/accounting/transactions" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
