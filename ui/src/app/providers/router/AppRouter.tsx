import { Suspense, type ReactNode } from 'react'
import { Skeleton } from 'antd'
import { Navigate, Route, Routes } from 'react-router-dom'
import { LoginPage } from '@/pages/LoginPage'
import { SignInLinkPage } from '@/pages/SignInLinkPage'
import { RegisterPage } from '@/pages/RegisterPage'
import { VerifyEmailPage } from '@/pages/VerifyEmailPage'
import { MyWorkPage } from '@/pages/MyWorkPage'
import { BoardPage } from '@/pages/BoardPage'
import { CyclesPage } from '@/pages/CyclesPage'
import { ActivePage } from '@/pages/ActivePage'
import { MyBacklogPage } from '@/pages/MyBacklogPage'
import { BacklogPage } from '@/pages/BacklogPage'
import { ArchivePage } from '@/pages/ArchivePage'
import { TicketPage } from '@/pages/TicketPage'
import { UsersPage } from '@/pages/UsersPage'
import { TeamPage } from '@/pages/TeamPage'
import { ReportPage } from '@/pages/ReportPage'
import { TeamReportPage } from '@/pages/TeamReportPage'
import { GitHubPage } from '@/pages/GitHubPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { HealthPage } from '@/pages/HealthPage'
import { ChangePasswordPage } from '@/pages/ChangePasswordPage'
import { AppShell } from '@/widgets/AppShell'
import { AuthGuard } from './AuthGuard'
import { RequireLead } from './RequireLead'
import {
  getRouteActive,
  getRouteArchive,
  getRouteBacklog,
  getRouteBoard,
  getRouteChangePassword,
  getRouteCycles,
  getRouteDaily,
  getRouteMeetings,
  getRouteDashboard,
  getRouteDocs,
  getRouteGitHub,
  getRouteHealth,
  getRouteLogin,
  getRouteMyBacklog,
  getRouteRegister,
  getRouteReport,
  getRouteRoadmap,
  getRouteRoot,
  getRouteSettings,
  getRouteSignInLink,
  getRouteTeam,
  getRouteTeamReport,
  getRouteTz,
  getRouteUsers,
  getRouteVerifyEmail,
  RoutePaths,
} from '@/shared/const/router'
import { lazyWithRetry } from '@/shared/lib/lazyWithRetry'
import { useLanguageContext } from '@/shared/lib/language'

// The first lazy page (D-16): the docs space loads on its first visit, not with the app. After a
// deploy an open tab's old chunk is gone: the import reloads the page once instead of failing.
const DocsPage = lazyWithRetry(() =>
  import('@/pages/DocsPage').then((m) => ({ default: m.DocsPage })),
)

// The roadmap loads on its first visit too (05.2-05), through the same chunk-reload helper.
const RoadmapPage = lazyWithRetry(() =>
  import('@/pages/RoadmapPage').then((m) => ({ default: m.RoadmapPage })),
)

// One phase (05.2-07): its own chunk, loaded on the first visit to a phase.
const PhasePage = lazyWithRetry(() =>
  import('@/pages/PhasePage').then((m) => ({ default: m.PhasePage })),
)

// The async daily (05.4-09): its own chunk, loaded on the first visit to /daily.
const DailyPage = lazyWithRetry(() =>
  import('@/pages/DailyPage').then((m) => ({ default: m.DailyPage })),
)
// The meetings page (07-16, D-17): its own chunk, loaded on the first visit to /meetings.
const MeetingsPage = lazyWithRetry(() =>
  import('@/pages/MeetingsPage').then((m) => ({ default: m.MeetingsPage })),
)
// The ТЗ coverage page (05.3-04): its own chunk, loaded on the first visit, for everyone.
const TzPage = lazyWithRetry(() => import('@/pages/TzPage').then((m) => ({ default: m.TzPage })))

const PageFallback = ({ children }: { children: ReactNode }) => (
  <Suspense fallback={<Skeleton active title paragraph={{ rows: 8 }} />}>{children}</Suspense>
)

export const AppRouter = () => {
  const { t } = useLanguageContext()
  return (
    <Routes>
      <Route path={getRouteLogin()} element={<LoginPage />} />
      {/* Public like /login: no AuthGuard (it never boots the session) and no app chrome (D-25). */}
      <Route path={getRouteSignInLink()} element={<SignInLinkPage />} />
      {/* The team's fixed registration link (D-27): no token, no invite check. */}
      <Route path={getRouteRegister()} element={<RegisterPage />} />
      <Route path={getRouteVerifyEmail()} element={<VerifyEmailPage />} />
      <Route path={getRouteHealth()} element={<HealthPage />} />
      {/* Needs the session but not the app chrome: no sidebar, header, bell or Cmd+K (UI-SPEC §4). */}
      <Route
        path={getRouteChangePassword()}
        element={
          <AuthGuard>
            <ChangePasswordPage />
          </AuthGuard>
        }
      />
      <Route
        element={
          <AuthGuard>
            <AppShell />
          </AuthGuard>
        }
      >
        <Route path={getRouteRoot()} element={<MyWorkPage />} />
        {/* The old Home: bookmarks, the post-login and change-password navigations land on My work. */}
        <Route path={getRouteDashboard()} element={<Navigate to={getRouteRoot()} replace />} />
        <Route path={getRouteBoard()} element={<BoardPage />} />
        <Route path={getRouteCycles()} element={<CyclesPage />} />
        <Route path={RoutePaths.cycle} element={<CyclesPage />} />
        <Route path={getRouteActive()} element={<ActivePage />} />
        <Route path={getRouteMyBacklog()} element={<MyBacklogPage />} />
        <Route path={getRouteBacklog()} element={<BacklogPage />} />
        <Route path={getRouteArchive()} element={<ArchivePage />} />
        <Route path={RoutePaths.ticket} element={<TicketPage />} />
        <Route path={getRouteTeam()} element={<TeamPage />} />
        {/* For everyone: every active teammate posts their own daily (D-13, D-18). */}
        <Route
          path={getRouteDaily()}
          element={
            <PageFallback>
              <DailyPage />
            </PageFallback>
          }
        />
        {/* For everyone: the team's meetings in the viewer's own zone (D-17). */}
        <Route
          path={getRouteMeetings()}
          element={
            <PageFallback>
              <MeetingsPage />
            </PageFallback>
          }
        />
        <Route path={getRouteReport()} element={<ReportPage />} />
        <Route
          path={getRouteTeamReport()}
          element={
            <RequireLead
              subTitle={t('report.leadOnlySubTitle')}
              action={{ label: t('report.goToMyReport'), to: getRouteReport() }}
            >
              <TeamReportPage />
            </RequireLead>
          }
        />
        <Route
          path={getRouteUsers()}
          element={
            <RequireLead>
              <UsersPage />
            </RequireLead>
          }
        />
        <Route
          path={getRouteGitHub()}
          element={
            // My work is Home (/). RequireLead's default label is 'Go to my work'; the GitHub copy
            // capitalises it (UI-SPEC "GitHub page"), so the action is passed explicitly.
            <RequireLead
              subTitle={t('github.leadOnlySubTitle')}
              action={{ label: t('common.goToMyWork'), to: getRouteRoot() }}
            >
              <GitHubPage />
            </RequireLead>
          }
        />
        <Route path={getRouteSettings()} element={<SettingsPage />} />
        {/* For everyone: lead controls hide by role and the server refuses writes (D-08, D-12). */}
        <Route
          path={getRouteRoadmap()}
          element={
            <PageFallback>
              <RoadmapPage />
            </PageFallback>
          }
        />
        <Route
          path={RoutePaths.phase}
          element={
            <PageFallback>
              <PhasePage />
            </PageFallback>
          }
        />
        {/* For everyone (D-13): lead controls hide by role and the server refuses writes (D-05). */}
        <Route
          path={getRouteTz()}
          element={
            <PageFallback>
              <TzPage />
            </PageFallback>
          }
        />
        {/* For everyone: lead-only controls hide by role and the server enforces (D-07, D-16). */}
        <Route
          path={getRouteDocs()}
          element={
            <PageFallback>
              <DocsPage />
            </PageFallback>
          }
        />
        <Route
          path={RoutePaths.docsPage}
          element={
            <PageFallback>
              <DocsPage />
            </PageFallback>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to={getRouteRoot()} replace />} />
    </Routes>
  )
}
