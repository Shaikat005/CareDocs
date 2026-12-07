import { QueryClientProvider } from "@tanstack/react-query"
import { BrowserRouter, Route, Routes } from "react-router"

import { RequireAuth } from "@/components/auth/RequireAuth.tsx"
import { WelcomeScreen } from "@/components/brand/WelcomeScreen.tsx"
import { AppShell } from "@/components/layout/AppShell.tsx"
import { AuthProvider } from "@/lib/auth.tsx"
import { ThemeProvider } from "@/lib/theme.tsx"
import { queryClient } from "@/lib/query.ts"
import { DocumentDetailPage } from "@/pages/DocumentDetailPage.tsx"
import { DocumentsPage } from "@/pages/DocumentsPage.tsx"
import { LoginPage } from "@/pages/LoginPage.tsx"
import { NotFoundPage } from "@/pages/NotFoundPage.tsx"
import { AnalyticsPage } from "@/pages/AnalyticsPage.tsx"
import { OverviewPage } from "@/pages/OverviewPage.tsx"
import { ReconciliationPage } from "@/pages/ReconciliationPage.tsx"
import { ReviewPage } from "@/pages/ReviewPage.tsx"
import { SearchPage } from "@/pages/SearchPage.tsx"
import { UploadPage } from "@/pages/UploadPage.tsx"

export function AppRoutes() {
  return (
    <ThemeProvider>
      <WelcomeScreen />
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<AppShell />}>
            <Route index element={<OverviewPage />} />
            <Route element={<RequireAuth />}>
              <Route path="upload" element={<UploadPage />} />
              <Route path="review" element={<ReviewPage />} />
              <Route path="reconciliation" element={<ReconciliationPage />} />
              <Route path="search" element={<SearchPage />} />
              <Route path="analytics" element={<AnalyticsPage />} />
              <Route path="documents" element={<DocumentsPage />} />
              <Route
                path="documents/:documentId"
                element={<DocumentDetailPage />}
              />
            </Route>
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </AuthProvider>
    </ThemeProvider>
  )
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  )
}
