/**
 * Інструмент: Claude
 * Застосування: Маршрутизація фронтенду (react-router-dom) — публічні
 * /login, /register, /invitations/:token; /board для кандидатів/менторів і
 * /admin/default-stages лише для адміністраторів.
 * Використання ШІ: Copilot — додано захищений маршрут /admin/users для FR-023.
 * Верифікація: Увійшов як адмін і відкрив /admin/users; під кандидатом
 * перевірив, що прямий перехід до цього маршруту відхиляється.
 * Використання ШІ: GitHub Copilot — адмін після входу спрямовується до
 * налаштувань етапів.
 * Верифікація: Увійшов як адмін і перевірив перенаправлення до налаштувань;
 * змінив, додав, видалив і переставив етапи, зберіг їх, зареєстрував
 * кандидата й перевірив набір на його новій дошці.
 * Використання ШІ: GitHub Copilot — додано захищений маршрут /analytics лише
 * для кандидатів (FR-019–FR-021).
 * Верифікація: Увійшов під кандидатом і ментором та звірив, що маршрут
 * аналітики відкривається лише кандидату.
 * Використання ШІ: Claude Code — маршрути /support (кандидат, ментор) і
 * /admin/support (адміністратор) для звернень у підтримку (FR-025).
 * Верифікація: перевірка типів (tsc) і tests/support.test.tsx.
 */

import { Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { BoardSetupPage } from "./pages/BoardSetupPage";
import { BoardPage } from "./pages/BoardPage";
import { InvitationPage } from "./pages/InvitationPage";
import { AdminStagesPage } from "./pages/AdminStagesPage";
import { AdminUsersPage } from "./pages/AdminUsersPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { SupportPage } from "./pages/SupportPage";
import { AdminSupportPage } from "./pages/AdminSupportPage";

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/invitations/:token" element={<InvitationPage />} />
        <Route
          element={
            <ProtectedRoute
              allowedRoles={["candidate", "mentor"]}
              redirectTo="/admin/default-stages"
            />
          }
        >
          <Route path="/board/setup" element={<BoardSetupPage />} />
          <Route path="/board" element={<BoardPage />} />
          <Route path="/support" element={<SupportPage />} />
        </Route>
        <Route
          element={
            <ProtectedRoute
              allowedRoles={["candidate"]}
              redirectTo="/board"
            />
          }
        >
          <Route path="/analytics" element={<AnalyticsPage />} />
        </Route>
        <Route
          element={
            <ProtectedRoute
              allowedRoles={["admin"]}
              redirectTo="/board"
            />
          }
        >
          <Route path="/admin/default-stages" element={<AdminStagesPage />} />
          <Route path="/admin/users" element={<AdminUsersPage />} />
          <Route path="/admin/support" element={<AdminSupportPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/board" replace />} />
      </Routes>
    </AuthProvider>
  );
}
