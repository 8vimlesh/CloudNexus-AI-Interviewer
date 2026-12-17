import { createRoot } from "react-dom/client";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { cache } from "./api";
import { Layout, Login, DashboardPage, Interviews } from "./App";
import { CandidatesPage, CandidateDetailPage } from "./Candidates";
import FeedbackReportPage from "./Feedback";
import Portal from "./Portal";
import "./index.css";
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={cache}>
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/interview/:token" element={<Portal />} />
        <Route element={<Layout />}>
          <Route index element={<DashboardPage />} />
          <Route path="candidates" element={<CandidatesPage />} />
          <Route path="candidates/:id" element={<CandidateDetailPage />} />
          <Route path="interviews" element={<Interviews />} />
          <Route path="feedback/:id" element={<FeedbackReportPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </QueryClientProvider>,
);
