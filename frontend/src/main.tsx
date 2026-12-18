import { createRoot } from "react-dom/client";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { cache } from "./lib/api";
import { DashboardPage, Interviews } from "./pages/App";
import { HRLogin, HRWorkspace, PasswordRecovery } from "./pages/Workspace";
import FeedbackReportPage from "./pages/Feedback";
import Portal from "./pages/Portal";
import "./index.css";
import "./components/editorial.css";
import "./styles/workspace.css";
import "./styles/contrast.css";
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={cache}>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HRLogin />} />
        <Route path="/login" element={<HRLogin />} />
        <Route path="/forgot-password" element={<PasswordRecovery />} />
        <Route path="/interview/:token" element={<Portal />} />
        <Route element={<HRWorkspace />}>
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="interviews" element={<Interviews />} />
          <Route path="feedback/:id" element={<FeedbackReportPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </QueryClientProvider>,
);
