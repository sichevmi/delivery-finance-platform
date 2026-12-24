import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../store/auth";

/** Защищает вложенные роуты: без токена — редирект на /login
 *  с запоминанием исходного пути (return-to). */
export default function RequireAuth() {
  const { isAuthenticated } = useAuth();
  const location = useLocation();

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return <Outlet />;
}
