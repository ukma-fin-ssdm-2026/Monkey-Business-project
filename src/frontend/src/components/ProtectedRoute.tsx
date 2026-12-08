/**
 * Інструмент: Claude
 * Застосування: Route-guard перевіряє автентифікацію та дозволені ролі,
 * спрямовуючи адміна до налаштувань стандартних етапів.
 * Використання ШІ: GitHub Copilot — додано маршрутизацію адмінів за роллю;
 * Верифікація: Увійшов як адмін і перевірив перехід до налаштувань; також
 * перевірив редагування, додавання, видалення, порядок і збереження етапів,
 * а після реєстрації кандидата — їх появу на новій дошці.
 */

import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

interface ProtectedRouteProps {
  allowedRoles?: ("candidate" | "mentor" | "admin")[];
  redirectTo?: string;
}

export function ProtectedRoute({
  allowedRoles,
  redirectTo = "/board",
}: ProtectedRouteProps) {
  const { user, isReady } = useAuth();
  if (!isReady) return null;
  if (!user) return <Navigate to="/login" replace />;
  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to={redirectTo} replace />;
  }
  return <Outlet />;
}
