import { lazy, Suspense } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { Protected } from './routes/Protected'

const Layout = lazy(() => import('./layouts/Layout').then(({ Layout }) => ({ default: Layout })))
const AdminLayout = lazy(() => import('./layouts/AdminLayout').then(({ AdminLayout }) => ({ default: AdminLayout })))
const Landing = lazy(() => import('./pages/Landing').then(({ Landing }) => ({ default: Landing })))
const Jobs = lazy(() => import('./pages/Jobs').then(({ Jobs }) => ({ default: Jobs })))
const JobDetail = lazy(() => import('./pages/JobDetail').then(({ JobDetail }) => ({ default: JobDetail })))
const Login = lazy(() => import('./pages/Login').then(({ Login }) => ({ default: Login })))
const Signup = lazy(() => import('./pages/Signup').then(({ Signup }) => ({ default: Signup })))
const ForgotPassword = lazy(() => import('./pages/ForgotPassword').then(({ ForgotPassword }) => ({ default: ForgotPassword })))
const Dashboard = lazy(() => import('./pages/Dashboard').then(({ Dashboard }) => ({ default: Dashboard })))
const Profile = lazy(() => import('./pages/Profile').then(({ Profile }) => ({ default: Profile })))
const Resume = lazy(() => import('./pages/Resume').then(({ Resume }) => ({ default: Resume })))
const ResumeImprovement = lazy(() => import('./pages/ResumeImprovement').then(({ ResumeImprovement }) => ({ default: ResumeImprovement })))
const Recommendations = lazy(() => import('./pages/Recommendations').then(({ Recommendations }) => ({ default: Recommendations })))
const Chatbot = lazy(() => import('./pages/Chatbot').then(({ Chatbot }) => ({ default: Chatbot })))
const SkillGap = lazy(() => import('./pages/SkillGap').then(({ SkillGap }) => ({ default: SkillGap })))
const SavedJobs = lazy(() => import('./pages/SavedJobs').then(({ SavedJobs }) => ({ default: SavedJobs })))
const Applications = lazy(() => import('./pages/Applications').then(({ Applications }) => ({ default: Applications })))
const Admin = lazy(() => import('./pages/Admin').then(({ Admin }) => ({ default: Admin })))
const AdminUsers = lazy(() => import('./pages/admin/AdminUsers').then(({ AdminUsers }) => ({ default: AdminUsers })))
const AdminJobs = lazy(() => import('./pages/admin/AdminJobs').then(({ AdminJobs }) => ({ default: AdminJobs })))
const AdminSources = lazy(() => import('./pages/admin/AdminSources').then(({ AdminSources }) => ({ default: AdminSources })))
const AdminCollections = lazy(() => import('./pages/admin/AdminCollections').then(({ AdminCollections }) => ({ default: AdminCollections })))
const AdminAnalytics = lazy(() => import('./pages/admin/AdminAnalytics').then(({ AdminAnalytics }) => ({ default: AdminAnalytics })))
const AdminAudit = lazy(() => import('./pages/admin/AdminAudit').then(({ AdminAudit }) => ({ default: AdminAudit })))

function PageLoading() {
  return (
    <div role="status" aria-live="polite" style={{ padding: 24, color: '#64748b' }}>
      Loading page…
    </div>
  )
}

export function App() {
  return (
    <Suspense fallback={<PageLoading />}>
      <Routes>
        <Route element={<Layout />}>
          {/* Public Routes */}
          <Route path="/" element={<Landing />} />
          <Route path="/jobs/:id" element={<JobDetail />} />
          <Route path="/login" element={<Login />} />
          <Route path="/signup" element={<Signup />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />

          {/* Protected Explore Jobs Route */}
          <Route element={<Protected allowAdmin />}>
            <Route path="/jobs" element={<Jobs />} />
          </Route>

          {/* Protected Student Routes */}
          <Route element={<Protected />}>
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/profile" element={<Profile />} />
            <Route path="/resume" element={<Resume />} />
            <Route path="/resume-improvement" element={<ResumeImprovement />} />
            <Route path="/recommendations" element={<Recommendations />} />
            <Route path="/chatbot" element={<Chatbot />} />
            <Route path="/skill-gap" element={<SkillGap />} />
            <Route path="/saved" element={<SavedJobs />} />
            <Route path="/applications" element={<Applications />} />
          </Route>

          {/* Protected Admin Routes */}
          <Route element={<Protected admin />}>
            <Route path="/admin" element={<AdminLayout />}>
              <Route index element={<Admin />} />
              <Route path="users" element={<AdminUsers />} />
              <Route path="jobs" element={<AdminJobs />} />
              <Route path="sources" element={<AdminSources />} />
              <Route path="collections" element={<AdminCollections />} />
              <Route path="analytics" element={<AdminAnalytics />} />
              <Route path="audit" element={<AdminAudit />} />
            </Route>
          </Route>

          {/* Fallback */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  )
}
export default App
