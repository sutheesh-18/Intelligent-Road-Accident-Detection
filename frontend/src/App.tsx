import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "./layouts/AppLayout";
import { useAuth } from "./hooks/useAuth";
import { Spinner } from "./components/ui";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import LiveMonitoring from "./pages/LiveMonitoring";
import VideoUpload from "./pages/VideoUpload";
import VideoAnalysis from "./pages/VideoAnalysis";
import VehicleDetection from "./pages/VehicleDetection";
import AccidentDetection from "./pages/AccidentDetection";
import SeverityAnalysis from "./pages/SeverityAnalysis";
import AccidentHistory from "./pages/AccidentHistory";
import AccidentDetails from "./pages/AccidentDetails";
import AlertManagement from "./pages/AlertManagement";
import Reports from "./pages/Reports";
import Settings from "./pages/Settings";

export default function App() {
  const { user, loading } = useAuth();
  if (loading) return <Spinner label="Starting..." />;
  if (!user) return <Routes><Route path="/login" element={<Login />} /><Route path="*" element={<Navigate to="/login" replace />} /></Routes>;
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Dashboard />} />
        <Route path="live" element={<LiveMonitoring />} />
        <Route path="upload" element={<VideoUpload />} />
        <Route path="analysis" element={<VideoAnalysis />} />
        <Route path="vehicles" element={<VehicleDetection />} />
        <Route path="detection" element={<AccidentDetection />} />
        <Route path="severity" element={<SeverityAnalysis />} />
        <Route path="history" element={<AccidentHistory />} />
        <Route path="accidents/:id" element={<AccidentDetails />} />
        <Route path="alerts" element={<AlertManagement />} />
        <Route path="reports" element={<Reports />} />
        <Route path="settings" element={<Settings />} />
        <Route path="login" element={<Navigate to="/" replace />} />
        <Route path="*" element={<div className="py-20 text-center text-muted">Page not found</div>} />
      </Route>
    </Routes>
  );
}
