import { QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router';

import AdminPage from './features/admin/AdminPage';
import RequireAdmin from './features/admin/RequireAdmin';
import AgentPage from './features/agent/AgentPage';
import DiscussionPage from './features/agent/DiscussionPage';
import AppointmentsPage from './features/appointments/AppointmentsPage';
import LoginPage from './features/auth/LoginPage';
import RequireSession from './features/auth/RequireSession';
import BodyPage from './features/body/BodyPage';
import CalendarReturnPage from './features/calendar/CalendarReturnPage';
import DocumentPage from './features/documents/DocumentPage';
import DocumentsPage from './features/documents/DocumentsPage';
import FoodSupplementsPage from './features/food-supplements/FoodSupplementsPage';
import AppShell from './features/layout/AppShell';
import MedicationsPage from './features/medications/MedicationsPage';
import MetricsPage from './features/metrics/MetricsPage';
import OverviewPage from './features/overview/OverviewPage';
import TimelinePage from './features/timeline/TimelinePage';
import OuraReturnPage from './features/trackers/OuraReturnPage';
import WithingsReturnPage from './features/trackers/WithingsReturnPage';
import { queryClient } from './shared/api/queryClient';
import { useTheme } from './shared/theme/useTheme';

export function AppRoutes() {
  useTheme(); // every page wears the saved theme, from the first load
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/google-calendar"
        element={
          <RequireSession>
            <CalendarReturnPage />
          </RequireSession>
        }
      />
      <Route
        path="/oura"
        element={
          <RequireSession>
            <OuraReturnPage />
          </RequireSession>
        }
      />
      <Route
        path="/withings"
        element={
          <RequireSession>
            <WithingsReturnPage />
          </RequireSession>
        }
      />
      <Route
        element={
          <RequireSession>
            <AppShell />
          </RequireSession>
        }
      >
        <Route path="/" element={<OverviewPage />} />
        <Route path="/body" element={<BodyPage />} />
        <Route path="/metrics" element={<MetricsPage />} />
        <Route path="/timeline" element={<TimelinePage />} />
        <Route path="/appointments" element={<AppointmentsPage />} />
        <Route path="/documents" element={<DocumentsPage />} />
        <Route path="/documents/:id" element={<DocumentPage />} />
        <Route path="/medications" element={<MedicationsPage />} />
        <Route path="/food-supplements" element={<FoodSupplementsPage />} />
        <Route path="/agent" element={<AgentPage />} />
        <Route path="/agent/:id" element={<DiscussionPage />} />
        <Route element={<RequireAdmin />}>
          <Route path="/admin" element={<AdminPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  );
}
