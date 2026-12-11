import { rtkApi as api } from "../rtkApi";
export const addTagTypes = [
  "auth",
  "meetings",
  "cycles",
  "daily",
  "docs",
  "github",
  "team",
  "meta",
  "roadmap",
  "reports",
  "telegram",
  "tz",
  "users",
] as const;
const injectedRtkApi = api
  .enhanceEndpoints({
    addTagTypes,
  })
  .injectEndpoints({
    endpoints: (build) => ({
      changePassword: build.mutation<
        ChangePasswordApiResponse,
        ChangePasswordApiArg
      >({
        query: (queryArg) => ({
          url: `/auth/change-password`,
          method: "POST",
          body: queryArg.changePasswordRequest,
        }),
        invalidatesTags: ["auth"],
      }),
      requestEmailLink: build.mutation<
        RequestEmailLinkApiResponse,
        RequestEmailLinkApiArg
      >({
        query: (queryArg) => ({
          url: `/auth/email-link`,
          method: "POST",
          body: queryArg.emailLinkRequest,
        }),
        invalidatesTags: ["auth"],
      }),
      signInWithCode: build.mutation<
        SignInWithCodeApiResponse,
        SignInWithCodeApiArg
      >({
        query: (queryArg) => ({
          url: `/auth/email-link/code`,
          method: "POST",
          body: queryArg.emailLinkCodeRequest,
        }),
        invalidatesTags: ["auth"],
      }),
      consumeEmailLink: build.mutation<
        ConsumeEmailLinkApiResponse,
        ConsumeEmailLinkApiArg
      >({
        query: (queryArg) => ({
          url: `/auth/email-link/consume`,
          method: "POST",
          body: queryArg.emailLinkConsumeRequest,
        }),
        invalidatesTags: ["auth"],
      }),
      login: build.mutation<LoginApiResponse, LoginApiArg>({
        query: (queryArg) => ({
          url: `/auth/login`,
          method: "POST",
          body: queryArg.loginRequest,
        }),
        invalidatesTags: ["auth"],
      }),
      logout: build.mutation<LogoutApiResponse, LogoutApiArg>({
        query: () => ({ url: `/auth/logout`, method: "POST" }),
        invalidatesTags: ["auth"],
      }),
      me: build.query<MeApiResponse, MeApiArg>({
        query: () => ({ url: `/auth/me` }),
        providesTags: ["auth"],
      }),
      getAuthOptions: build.query<
        GetAuthOptionsApiResponse,
        GetAuthOptionsApiArg
      >({
        query: () => ({ url: `/auth/options` }),
        providesTags: ["auth"],
      }),
      refresh: build.mutation<RefreshApiResponse, RefreshApiArg>({
        query: (queryArg) => ({
          url: `/auth/refresh`,
          method: "POST",
          cookies: {
            skutickr_refresh_token: queryArg.skutickrRefreshToken,
          },
        }),
        invalidatesTags: ["auth"],
      }),
      register: build.mutation<RegisterApiResponse, RegisterApiArg>({
        query: (queryArg) => ({
          url: `/auth/register`,
          method: "POST",
          body: queryArg.registerRequest,
        }),
        invalidatesTags: ["auth"],
      }),
      verifyEmail: build.mutation<VerifyEmailApiResponse, VerifyEmailApiArg>({
        query: (queryArg) => ({
          url: `/auth/verify-email`,
          method: "POST",
          body: queryArg.verifyEmailRequest,
        }),
        invalidatesTags: ["auth"],
      }),
      resendVerification: build.mutation<
        ResendVerificationApiResponse,
        ResendVerificationApiArg
      >({
        query: () => ({ url: `/auth/verify-email/resend`, method: "POST" }),
        invalidatesTags: ["auth"],
      }),
      deleteCalendarFeed: build.mutation<
        DeleteCalendarFeedApiResponse,
        DeleteCalendarFeedApiArg
      >({
        query: () => ({ url: `/calendar/feed`, method: "DELETE" }),
        invalidatesTags: ["meetings"],
      }),
      getCalendarFeed: build.query<
        GetCalendarFeedApiResponse,
        GetCalendarFeedApiArg
      >({
        query: () => ({ url: `/calendar/feed` }),
        providesTags: ["meetings"],
      }),
      createCalendarFeed: build.mutation<
        CreateCalendarFeedApiResponse,
        CreateCalendarFeedApiArg
      >({
        query: () => ({ url: `/calendar/feed`, method: "POST" }),
        invalidatesTags: ["meetings"],
      }),
      listCycles: build.query<ListCyclesApiResponse, ListCyclesApiArg>({
        query: (queryArg) => ({
          url: `/cycles`,
          params: {
            status: queryArg.status,
            limit: queryArg.limit,
          },
        }),
        providesTags: ["cycles"],
      }),
      getCycle: build.query<GetCycleApiResponse, GetCycleApiArg>({
        query: (queryArg) => ({ url: `/cycles/${queryArg.cycle}` }),
        providesTags: ["cycles"],
      }),
      closeCycle: build.mutation<CloseCycleApiResponse, CloseCycleApiArg>({
        query: (queryArg) => ({
          url: `/cycles/${queryArg.cycle}/close`,
          method: "POST",
          body: queryArg.closeCycleRequest,
        }),
        invalidatesTags: ["cycles"],
      }),
      cycleHistory: build.query<CycleHistoryApiResponse, CycleHistoryApiArg>({
        query: (queryArg) => ({ url: `/cycles/${queryArg.cycle}/history` }),
        providesTags: ["cycles"],
      }),
      planCycle: build.mutation<PlanCycleApiResponse, PlanCycleApiArg>({
        query: (queryArg) => ({
          url: `/cycles/${queryArg.cycle}/plan`,
          method: "POST",
          body: queryArg.planRequest,
        }),
        invalidatesTags: ["cycles"],
      }),
      cycleUnassigned: build.query<
        CycleUnassignedApiResponse,
        CycleUnassignedApiArg
      >({
        query: (queryArg) => ({ url: `/cycles/${queryArg.cycle}/unassigned` }),
        providesTags: ["cycles"],
      }),
      getDailyDay: build.query<GetDailyDayApiResponse, GetDailyDayApiArg>({
        query: (queryArg) => ({
          url: `/daily`,
          params: {
            day: queryArg.day,
          },
        }),
        providesTags: ["daily"],
      }),
      getDailyHistory: build.query<
        GetDailyHistoryApiResponse,
        GetDailyHistoryApiArg
      >({
        query: (queryArg) => ({
          url: `/daily/history`,
          params: {
            user: queryArg.user,
            before: queryArg.before,
            limit: queryArg.limit,
          },
        }),
        providesTags: ["daily"],
      }),
      getMyDaily: build.query<GetMyDailyApiResponse, GetMyDailyApiArg>({
        query: () => ({ url: `/daily/me` }),
        providesTags: ["daily"],
      }),
      putMyDaily: build.mutation<PutMyDailyApiResponse, PutMyDailyApiArg>({
        query: (queryArg) => ({
          url: `/daily/me`,
          method: "PUT",
          body: queryArg.dailyPut,
        }),
        invalidatesTags: ["daily"],
      }),
      deleteDocComment: build.mutation<
        DeleteDocCommentApiResponse,
        DeleteDocCommentApiArg
      >({
        query: (queryArg) => ({
          url: `/docs/comments/${queryArg.commentId}`,
          method: "DELETE",
        }),
        invalidatesTags: ["docs"],
      }),
      editDocComment: build.mutation<
        EditDocCommentApiResponse,
        EditDocCommentApiArg
      >({
        query: (queryArg) => ({
          url: `/docs/comments/${queryArg.commentId}`,
          method: "PATCH",
          body: queryArg.docCommentPatch,
        }),
        invalidatesTags: ["docs"],
      }),
      createDocPage: build.mutation<
        CreateDocPageApiResponse,
        CreateDocPageApiArg
      >({
        query: (queryArg) => ({
          url: `/docs/pages`,
          method: "POST",
          body: queryArg.docCreateRequest,
        }),
        invalidatesTags: ["docs"],
      }),
      getDocPage: build.query<GetDocPageApiResponse, GetDocPageApiArg>({
        query: (queryArg) => ({ url: `/docs/pages/by-path/${queryArg.path}` }),
        providesTags: ["docs"],
      }),
      saveDocPage: build.mutation<SaveDocPageApiResponse, SaveDocPageApiArg>({
        query: (queryArg) => ({
          url: `/docs/pages/${queryArg.pageId}`,
          method: "PUT",
          body: queryArg.docSaveRequest,
        }),
        invalidatesTags: ["docs"],
      }),
      archiveDocPage: build.mutation<
        ArchiveDocPageApiResponse,
        ArchiveDocPageApiArg
      >({
        query: (queryArg) => ({
          url: `/docs/pages/${queryArg.pageId}/archive`,
          method: "POST",
        }),
        invalidatesTags: ["docs"],
      }),
      listDocComments: build.query<
        ListDocCommentsApiResponse,
        ListDocCommentsApiArg
      >({
        query: (queryArg) => ({
          url: `/docs/pages/${queryArg.pageId}/comments`,
        }),
        providesTags: ["docs"],
      }),
      addDocComment: build.mutation<
        AddDocCommentApiResponse,
        AddDocCommentApiArg
      >({
        query: (queryArg) => ({
          url: `/docs/pages/${queryArg.pageId}/comments`,
          method: "POST",
          body: queryArg.docCommentCreate,
        }),
        invalidatesTags: ["docs"],
      }),
      listDocBacklinks: build.query<
        ListDocBacklinksApiResponse,
        ListDocBacklinksApiArg
      >({
        query: (queryArg) => ({
          url: `/docs/pages/${queryArg.pageId}/linked-from`,
        }),
        providesTags: ["docs"],
      }),
      unarchiveDocPage: build.mutation<
        UnarchiveDocPageApiResponse,
        UnarchiveDocPageApiArg
      >({
        query: (queryArg) => ({
          url: `/docs/pages/${queryArg.pageId}/unarchive`,
          method: "POST",
        }),
        invalidatesTags: ["docs"],
      }),
      listDocVersions: build.query<
        ListDocVersionsApiResponse,
        ListDocVersionsApiArg
      >({
        query: (queryArg) => ({
          url: `/docs/pages/${queryArg.pageId}/versions`,
        }),
        providesTags: ["docs"],
      }),
      getDocVersion: build.query<GetDocVersionApiResponse, GetDocVersionApiArg>(
        {
          query: (queryArg) => ({
            url: `/docs/pages/${queryArg.pageId}/versions/${queryArg.version}`,
          }),
          providesTags: ["docs"],
        },
      ),
      searchDocs: build.query<SearchDocsApiResponse, SearchDocsApiArg>({
        query: (queryArg) => ({
          url: `/docs/search`,
          params: {
            q: queryArg.q,
            limit: queryArg.limit,
          },
        }),
        providesTags: ["docs"],
      }),
      listDocTree: build.query<ListDocTreeApiResponse, ListDocTreeApiArg>({
        query: () => ({ url: `/docs/tree` }),
        providesTags: ["docs"],
      }),
      listGithubDeliveries: build.query<
        ListGithubDeliveriesApiResponse,
        ListGithubDeliveriesApiArg
      >({
        query: (queryArg) => ({
          url: `/github/deliveries`,
          params: {
            limit: queryArg.limit,
          },
        }),
        providesTags: ["github"],
      }),
      resyncGithub: build.mutation<ResyncGithubApiResponse, ResyncGithubApiArg>(
        {
          query: (queryArg) => ({
            url: `/github/resync`,
            method: "POST",
            body: queryArg.resyncRequest,
          }),
          invalidatesTags: ["github"],
        },
      ),
      resyncDbSchema: build.mutation<
        ResyncDbSchemaApiResponse,
        ResyncDbSchemaApiArg
      >({
        query: () => ({ url: `/github/schema/resync`, method: "POST" }),
        invalidatesTags: ["github"],
      }),
      getGithubStatus: build.query<
        GetGithubStatusApiResponse,
        GetGithubStatusApiArg
      >({
        query: () => ({ url: `/github/status` }),
        providesTags: ["github"],
      }),
      listUnmappedAccounts: build.query<
        ListUnmappedAccountsApiResponse,
        ListUnmappedAccountsApiArg
      >({
        query: () => ({ url: `/github/unmapped` }),
        providesTags: ["github"],
      }),
      dismissUnmappedAccount: build.mutation<
        DismissUnmappedAccountApiResponse,
        DismissUnmappedAccountApiArg
      >({
        query: (queryArg) => ({
          url: `/github/unmapped/${queryArg.accountId}/dismiss`,
          method: "POST",
        }),
        invalidatesTags: ["github"],
      }),
      mapUnmappedAccount: build.mutation<
        MapUnmappedAccountApiResponse,
        MapUnmappedAccountApiArg
      >({
        query: (queryArg) => ({
          url: `/github/unmapped/${queryArg.accountId}/map`,
          method: "POST",
          body: queryArg.mapUnmappedRequest,
        }),
        invalidatesTags: ["github"],
      }),
      availableTickets: build.query<
        AvailableTicketsApiResponse,
        AvailableTicketsApiArg
      >({
        query: (queryArg) => ({
          url: `/me/available-tickets`,
          params: {
            area: queryArg.area,
            phase: queryArg.phase,
            limit: queryArg.limit,
          },
        }),
        providesTags: ["team"],
      }),
      nextTickets: build.query<NextTicketsApiResponse, NextTicketsApiArg>({
        query: (queryArg) => ({
          url: `/me/next-tickets`,
          params: {
            limit: queryArg.limit,
          },
        }),
        providesTags: ["team"],
      }),
      getMyWork: build.query<GetMyWorkApiResponse, GetMyWorkApiArg>({
        query: () => ({ url: `/me/work` }),
        providesTags: ["team"],
      }),
      listMeetings: build.query<ListMeetingsApiResponse, ListMeetingsApiArg>({
        query: (queryArg) => ({
          url: `/meetings`,
          params: {
            from: queryArg["from"],
            to: queryArg.to,
          },
        }),
        providesTags: ["meetings"],
      }),
      createMeeting: build.mutation<
        CreateMeetingApiResponse,
        CreateMeetingApiArg
      >({
        query: (queryArg) => ({
          url: `/meetings`,
          method: "POST",
          body: queryArg.meetingCreate,
        }),
        invalidatesTags: ["meetings"],
      }),
      getMeetingPrefs: build.query<
        GetMeetingPrefsApiResponse,
        GetMeetingPrefsApiArg
      >({
        query: () => ({ url: `/meetings/prefs` }),
        providesTags: ["meetings"],
      }),
      putMeetingPrefs: build.mutation<
        PutMeetingPrefsApiResponse,
        PutMeetingPrefsApiArg
      >({
        query: (queryArg) => ({
          url: `/meetings/prefs`,
          method: "PUT",
          body: queryArg.meetingPrefsPut,
        }),
        invalidatesTags: ["meetings"],
      }),
      getMeeting: build.query<GetMeetingApiResponse, GetMeetingApiArg>({
        query: (queryArg) => ({ url: `/meetings/${queryArg.meetingId}` }),
        providesTags: ["meetings"],
      }),
      updateMeeting: build.mutation<
        UpdateMeetingApiResponse,
        UpdateMeetingApiArg
      >({
        query: (queryArg) => ({
          url: `/meetings/${queryArg.meetingId}`,
          method: "PATCH",
          body: queryArg.meetingPatch,
        }),
        invalidatesTags: ["meetings"],
      }),
      cancelMeeting: build.mutation<
        CancelMeetingApiResponse,
        CancelMeetingApiArg
      >({
        query: (queryArg) => ({
          url: `/meetings/${queryArg.meetingId}/cancel`,
          method: "POST",
        }),
        invalidatesTags: ["meetings"],
      }),
      getMeetingOccurrence: build.query<
        GetMeetingOccurrenceApiResponse,
        GetMeetingOccurrenceApiArg
      >({
        query: (queryArg) => ({
          url: `/meetings/${queryArg.meetingId}/occurrences/${queryArg.occurrenceDate}`,
        }),
        providesTags: ["meetings"],
      }),
      deleteMeetingException: build.mutation<
        DeleteMeetingExceptionApiResponse,
        DeleteMeetingExceptionApiArg
      >({
        query: (queryArg) => ({
          url: `/meetings/${queryArg.meetingId}/occurrences/${queryArg.occurrenceDate}/exception`,
          method: "DELETE",
        }),
        invalidatesTags: ["meetings"],
      }),
      putMeetingException: build.mutation<
        PutMeetingExceptionApiResponse,
        PutMeetingExceptionApiArg
      >({
        query: (queryArg) => ({
          url: `/meetings/${queryArg.meetingId}/occurrences/${queryArg.occurrenceDate}/exception`,
          method: "PUT",
          body: queryArg.exceptionPut,
        }),
        invalidatesTags: ["meetings"],
      }),
      createMeetingNotes: build.mutation<
        CreateMeetingNotesApiResponse,
        CreateMeetingNotesApiArg
      >({
        query: (queryArg) => ({
          url: `/meetings/${queryArg.meetingId}/occurrences/${queryArg.occurrenceDate}/notes`,
          method: "POST",
        }),
        invalidatesTags: ["meetings"],
      }),
      deleteMeetingRsvp: build.mutation<
        DeleteMeetingRsvpApiResponse,
        DeleteMeetingRsvpApiArg
      >({
        query: (queryArg) => ({
          url: `/meetings/${queryArg.meetingId}/occurrences/${queryArg.occurrenceDate}/rsvp`,
          method: "DELETE",
        }),
        invalidatesTags: ["meetings"],
      }),
      putMeetingRsvp: build.mutation<
        PutMeetingRsvpApiResponse,
        PutMeetingRsvpApiArg
      >({
        query: (queryArg) => ({
          url: `/meetings/${queryArg.meetingId}/occurrences/${queryArg.occurrenceDate}/rsvp`,
          method: "PUT",
          body: queryArg.rsvpPut,
        }),
        invalidatesTags: ["meetings"],
      }),
      listTimezones: build.query<ListTimezonesApiResponse, ListTimezonesApiArg>(
        {
          query: () => ({ url: `/meta/timezones` }),
          providesTags: ["meta"],
        },
      ),
      listPhases: build.query<ListPhasesApiResponse, ListPhasesApiArg>({
        query: (queryArg) => ({
          url: `/phases`,
          params: {
            view: queryArg.view,
            area: queryArg.area,
            q: queryArg.q,
          },
        }),
        providesTags: ["roadmap"],
      }),
      createPhase: build.mutation<CreatePhaseApiResponse, CreatePhaseApiArg>({
        query: (queryArg) => ({
          url: `/phases`,
          method: "POST",
          body: queryArg.phaseCreate,
        }),
        invalidatesTags: ["roadmap"],
      }),
      deletePhase: build.mutation<DeletePhaseApiResponse, DeletePhaseApiArg>({
        query: (queryArg) => ({
          url: `/phases/${queryArg.num}`,
          method: "DELETE",
        }),
        invalidatesTags: ["roadmap"],
      }),
      getPhase: build.query<GetPhaseApiResponse, GetPhaseApiArg>({
        query: (queryArg) => ({ url: `/phases/${queryArg.num}` }),
        providesTags: ["roadmap"],
      }),
      updatePhase: build.mutation<UpdatePhaseApiResponse, UpdatePhaseApiArg>({
        query: (queryArg) => ({
          url: `/phases/${queryArg.num}`,
          method: "PATCH",
          body: queryArg.phasePatch,
        }),
        invalidatesTags: ["roadmap"],
      }),
      getPhaseGraph: build.query<GetPhaseGraphApiResponse, GetPhaseGraphApiArg>(
        {
          query: (queryArg) => ({ url: `/phases/${queryArg.num}/graph` }),
          providesTags: ["roadmap"],
        },
      ),
      getMyReport: build.query<GetMyReportApiResponse, GetMyReportApiArg>({
        query: (queryArg) => ({
          url: `/reports/me`,
          params: {
            cycle: queryArg.cycle,
          },
        }),
        providesTags: ["reports"],
      }),
      getTeamReport: build.query<GetTeamReportApiResponse, GetTeamReportApiArg>(
        {
          query: (queryArg) => ({
            url: `/reports/team`,
            params: {
              cycle: queryArg.cycle,
            },
          }),
          providesTags: ["reports"],
        },
      ),
      createMissingDrafts: build.mutation<
        CreateMissingDraftsApiResponse,
        CreateMissingDraftsApiArg
      >({
        query: (queryArg) => ({
          url: `/reports/team/drafts`,
          method: "POST",
          body: queryArg.createDraftsRequest,
        }),
        invalidatesTags: ["reports"],
      }),
      postTeamReportTelegram: build.mutation<
        PostTeamReportTelegramApiResponse,
        PostTeamReportTelegramApiArg
      >({
        query: (queryArg) => ({
          url: `/reports/team/telegram`,
          method: "POST",
          body: queryArg.teamTelegramPostRequest,
        }),
        invalidatesTags: ["reports"],
      }),
      saveReport: build.mutation<SaveReportApiResponse, SaveReportApiArg>({
        query: (queryArg) => ({
          url: `/reports/${queryArg.reportId}`,
          method: "PUT",
          body: queryArg.reportSaveRequest,
        }),
        invalidatesTags: ["reports"],
      }),
      regenerateReport: build.mutation<
        RegenerateReportApiResponse,
        RegenerateReportApiArg
      >({
        query: (queryArg) => ({
          url: `/reports/${queryArg.reportId}/regenerate`,
          method: "POST",
          body: queryArg.reportRegenerateRequest,
        }),
        invalidatesTags: ["reports"],
      }),
      submitReport: build.mutation<SubmitReportApiResponse, SubmitReportApiArg>(
        {
          query: (queryArg) => ({
            url: `/reports/${queryArg.reportId}/submit`,
            method: "POST",
            body: queryArg.reportSubmitRequest,
          }),
          invalidatesTags: ["reports"],
        },
      ),
      getRoadmap: build.query<GetRoadmapApiResponse, GetRoadmapApiArg>({
        query: () => ({ url: `/roadmap` }),
        providesTags: ["roadmap"],
      }),
      importRoadmap: build.mutation<
        ImportRoadmapApiResponse,
        ImportRoadmapApiArg
      >({
        query: (queryArg) => ({
          url: `/roadmap/import`,
          method: "POST",
          body: queryArg.roadmapImportRequest,
        }),
        invalidatesTags: ["roadmap"],
      }),
      specProgress: build.query<SpecProgressApiResponse, SpecProgressApiArg>({
        query: () => ({ url: `/specs/progress` }),
        providesTags: ["team"],
      }),
      listSystemJobs: build.query<
        ListSystemJobsApiResponse,
        ListSystemJobsApiArg
      >({
        query: () => ({ url: `/system/jobs` }),
        providesTags: ["github"],
      }),
      getTeamSettings: build.query<
        GetTeamSettingsApiResponse,
        GetTeamSettingsApiArg
      >({
        query: () => ({ url: `/team/settings` }),
        providesTags: ["team"],
      }),
      patchTeamSettings: build.mutation<
        PatchTeamSettingsApiResponse,
        PatchTeamSettingsApiArg
      >({
        query: (queryArg) => ({
          url: `/team/settings`,
          method: "PATCH",
          body: queryArg.teamSettingsPatch,
        }),
        invalidatesTags: ["team"],
      }),
      teamStatus: build.query<TeamStatusApiResponse, TeamStatusApiArg>({
        query: () => ({ url: `/team/status` }),
        providesTags: ["team"],
      }),
      deleteTelegramLink: build.mutation<
        DeleteTelegramLinkApiResponse,
        DeleteTelegramLinkApiArg
      >({
        query: () => ({ url: `/telegram/link`, method: "DELETE" }),
        invalidatesTags: ["telegram"],
      }),
      createTelegramLink: build.mutation<
        CreateTelegramLinkApiResponse,
        CreateTelegramLinkApiArg
      >({
        query: () => ({ url: `/telegram/link`, method: "POST" }),
        invalidatesTags: ["telegram"],
      }),
      getTelegramMe: build.query<GetTelegramMeApiResponse, GetTelegramMeApiArg>(
        {
          query: () => ({ url: `/telegram/me` }),
          providesTags: ["telegram"],
        },
      ),
      setTelegramNotify: build.mutation<
        SetTelegramNotifyApiResponse,
        SetTelegramNotifyApiArg
      >({
        query: (queryArg) => ({
          url: `/telegram/notify`,
          method: "PUT",
          body: queryArg.telegramNotifyRequest,
        }),
        invalidatesTags: ["telegram"],
      }),
      deleteTeamChat: build.mutation<
        DeleteTeamChatApiResponse,
        DeleteTeamChatApiArg
      >({
        query: () => ({ url: `/telegram/team-chat`, method: "DELETE" }),
        invalidatesTags: ["telegram"],
      }),
      getTeamChat: build.query<GetTeamChatApiResponse, GetTeamChatApiArg>({
        query: () => ({ url: `/telegram/team-chat` }),
        providesTags: ["telegram"],
      }),
      createTeamChatToken: build.mutation<
        CreateTeamChatTokenApiResponse,
        CreateTeamChatTokenApiArg
      >({
        query: () => ({ url: `/telegram/team-chat/token`, method: "POST" }),
        invalidatesTags: ["telegram"],
      }),
      getTicketDevelopment: build.query<
        GetTicketDevelopmentApiResponse,
        GetTicketDevelopmentApiArg
      >({
        query: (queryArg) => ({
          url: `/tickets/${queryArg.ticketRef}/development`,
        }),
        providesTags: ["github"],
      }),
      takeTicket: build.mutation<TakeTicketApiResponse, TakeTicketApiArg>({
        query: (queryArg) => ({
          url: `/tickets/${queryArg.ticketRef}/take`,
          method: "POST",
        }),
        invalidatesTags: ["cycles"],
      }),
      getTzOverview: build.query<GetTzOverviewApiResponse, GetTzOverviewApiArg>(
        {
          query: (queryArg) => ({
            url: `/tz`,
            params: {
              scope: queryArg.scope,
            },
          }),
          providesTags: ["tz"],
        },
      ),
      importTz: build.mutation<ImportTzApiResponse, ImportTzApiArg>({
        query: (queryArg) => ({
          url: `/tz/import`,
          method: "POST",
          body: queryArg.tzImportRequest,
        }),
        invalidatesTags: ["tz"],
      }),
      listTzItems: build.query<ListTzItemsApiResponse, ListTzItemsApiArg>({
        query: (queryArg) => ({
          url: `/tz/items`,
          params: {
            scope: queryArg.scope,
            section: queryArg.section,
            status: queryArg.status,
            uncovered: queryArg.uncovered,
            differs: queryArg.differs,
            q: queryArg.q,
          },
        }),
        providesTags: ["tz"],
      }),
      getTzItem: build.query<GetTzItemApiResponse, GetTzItemApiArg>({
        query: (queryArg) => ({ url: `/tz/items/${queryArg.code}` }),
        providesTags: ["tz"],
      }),
      updateTzItem: build.mutation<UpdateTzItemApiResponse, UpdateTzItemApiArg>(
        {
          query: (queryArg) => ({
            url: `/tz/items/${queryArg.code}`,
            method: "PATCH",
            body: queryArg.tzItemPatch,
          }),
          invalidatesTags: ["tz"],
        },
      ),
      listUsers: build.query<ListUsersApiResponse, ListUsersApiArg>({
        query: () => ({ url: `/users` }),
        providesTags: ["users"],
      }),
      createUser: build.mutation<CreateUserApiResponse, CreateUserApiArg>({
        query: (queryArg) => ({
          url: `/users`,
          method: "POST",
          body: queryArg.userCreateRequest,
        }),
        invalidatesTags: ["users"],
      }),
      deactivateUser: build.mutation<
        DeactivateUserApiResponse,
        DeactivateUserApiArg
      >({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}`,
          method: "DELETE",
        }),
        invalidatesTags: ["users"],
      }),
      getUser: build.query<GetUserApiResponse, GetUserApiArg>({
        query: (queryArg) => ({ url: `/users/${queryArg.userId}` }),
        providesTags: ["users"],
      }),
      patchUser: build.mutation<PatchUserApiResponse, PatchUserApiArg>({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}`,
          method: "PATCH",
          body: queryArg.userPatchRequest,
        }),
        invalidatesTags: ["users"],
      }),
      createLoginLink: build.mutation<
        CreateLoginLinkApiResponse,
        CreateLoginLinkApiArg
      >({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}/login-link`,
          method: "POST",
        }),
        invalidatesTags: ["users"],
      }),
      reactivateUser: build.mutation<
        ReactivateUserApiResponse,
        ReactivateUserApiArg
      >({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}/reactivate`,
          method: "POST",
        }),
        invalidatesTags: ["users"],
      }),
      resetPassword: build.mutation<
        ResetPasswordApiResponse,
        ResetPasswordApiArg
      >({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}/reset-password`,
          method: "POST",
        }),
        invalidatesTags: ["users"],
      }),
      setUserRole: build.mutation<SetUserRoleApiResponse, SetUserRoleApiArg>({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}/role`,
          method: "PATCH",
          body: queryArg.roleChangeRequest,
        }),
        invalidatesTags: ["users"],
      }),
      getWip: build.query<GetWipApiResponse, GetWipApiArg>({
        query: () => ({ url: `/wip` }),
        providesTags: ["team"],
      }),
    }),
    overrideExisting: false,
  });
export { injectedRtkApi as trackerApi };
export type ChangePasswordApiResponse =
  /** status 200 Successful Response */ LoginResponse;
export type ChangePasswordApiArg = {
  changePasswordRequest: ChangePasswordRequest;
};
export type RequestEmailLinkApiResponse =
  /** status 202 Successful Response */ EmailLinkAccepted;
export type RequestEmailLinkApiArg = {
  emailLinkRequest: EmailLinkRequest;
};
export type SignInWithCodeApiResponse =
  /** status 200 Successful Response */ LoginResponse;
export type SignInWithCodeApiArg = {
  emailLinkCodeRequest: EmailLinkCodeRequest;
};
export type ConsumeEmailLinkApiResponse =
  /** status 200 Successful Response */ LoginResponse;
export type ConsumeEmailLinkApiArg = {
  emailLinkConsumeRequest: EmailLinkConsumeRequest;
};
export type LoginApiResponse =
  /** status 200 Successful Response */ LoginResponse;
export type LoginApiArg = {
  loginRequest: LoginRequest;
};
export type LogoutApiResponse = /** status 200 Successful Response */ {
  [key: string]: any;
};
export type LogoutApiArg = void;
export type MeApiResponse = /** status 200 Successful Response */ UserResponse;
export type MeApiArg = void;
export type GetAuthOptionsApiResponse =
  /** status 200 Successful Response */ AuthOptionsResponse;
export type GetAuthOptionsApiArg = void;
export type RefreshApiResponse =
  /** status 200 Successful Response */ RefreshResponse;
export type RefreshApiArg = {
  skutickrRefreshToken?: string | null;
};
export type RegisterApiResponse =
  /** status 201 Successful Response */ LoginResponse;
export type RegisterApiArg = {
  registerRequest: RegisterRequest;
};
export type VerifyEmailApiResponse =
  /** status 200 Successful Response */ VerifyEmailResponse;
export type VerifyEmailApiArg = {
  verifyEmailRequest: VerifyEmailRequest;
};
export type ResendVerificationApiResponse =
  /** status 202 Successful Response */ VerifyResendAccepted;
export type ResendVerificationApiArg = void;
export type DeleteCalendarFeedApiResponse = unknown;
export type DeleteCalendarFeedApiArg = void;
export type GetCalendarFeedApiResponse =
  /** status 200 Successful Response */ CalendarFeedStatus;
export type GetCalendarFeedApiArg = void;
export type CreateCalendarFeedApiResponse =
  /** status 201 Successful Response */ CalendarFeedCreated;
export type CreateCalendarFeedApiArg = void;
export type ListCyclesApiResponse =
  /** status 200 Successful Response */ CycleListResponse;
export type ListCyclesApiArg = {
  status?: ("planned" | "active" | "closed") | null;
  limit?: number;
};
export type GetCycleApiResponse =
  /** status 200 Successful Response */ CycleDetailResponse;
export type GetCycleApiArg = {
  /** current | next | 2026-W46 */
  cycle: string;
};
export type CloseCycleApiResponse =
  /** status 200 Successful Response */ CloseCycleResponse;
export type CloseCycleApiArg = {
  /** current | next | 2026-W46 */
  cycle: string;
  closeCycleRequest: CloseCycleRequest;
};
export type CycleHistoryApiResponse =
  /** status 200 Successful Response */ CycleHistoryResponse;
export type CycleHistoryApiArg = {
  /** current | next | 2026-W46 */
  cycle: string;
};
export type PlanCycleApiResponse =
  /** status 200 Successful Response */ PlanResponse;
export type PlanCycleApiArg = {
  /** current | next | 2026-W46 */
  cycle: string;
  planRequest: PlanRequest;
};
export type CycleUnassignedApiResponse =
  /** status 200 Successful Response */ UnassignedResponse;
export type CycleUnassignedApiArg = {
  /** current | next | 2026-W46 */
  cycle: string;
};
export type GetDailyDayApiResponse =
  /** status 200 Successful Response */ DailyDayResponse;
export type GetDailyDayApiArg = {
  /** YYYY-MM-DD or `today` (the default) */
  day?: string | null;
};
export type GetDailyHistoryApiResponse =
  /** status 200 Successful Response */ DailyHistoryResponse;
export type GetDailyHistoryApiArg = {
  /** A user id or `me`; leave out for the team */
  user?: string | null;
  /** YYYY-MM-DD; the window ends the day before */
  before?: string | null;
  limit?: number;
};
export type GetMyDailyApiResponse =
  /** status 200 Successful Response */ MyDailyResponse;
export type GetMyDailyApiArg = void;
export type PutMyDailyApiResponse =
  /** status 200 Successful Response */ DailyPost;
export type PutMyDailyApiArg = {
  dailyPut: DailyPut;
};
export type DeleteDocCommentApiResponse = unknown;
export type DeleteDocCommentApiArg = {
  commentId: number;
};
export type EditDocCommentApiResponse =
  /** status 200 Successful Response */ DocCommentResponse;
export type EditDocCommentApiArg = {
  commentId: number;
  docCommentPatch: DocCommentPatch;
};
export type CreateDocPageApiResponse =
  /** status 201 Successful Response */ DocPageResponse;
export type CreateDocPageApiArg = {
  docCreateRequest: DocCreateRequest;
};
export type GetDocPageApiResponse =
  /** status 200 Successful Response */ DocPageResponse;
export type GetDocPageApiArg = {
  path: string;
};
export type SaveDocPageApiResponse =
  /** status 200 Successful Response */ DocSaveResponse;
export type SaveDocPageApiArg = {
  pageId: number;
  docSaveRequest: DocSaveRequest;
};
export type ArchiveDocPageApiResponse =
  /** status 200 Successful Response */ DocPageResponse;
export type ArchiveDocPageApiArg = {
  pageId: number;
};
export type ListDocCommentsApiResponse =
  /** status 200 Successful Response */ DocCommentListResponse;
export type ListDocCommentsApiArg = {
  pageId: number;
};
export type AddDocCommentApiResponse =
  /** status 201 Successful Response */ DocCommentResponse;
export type AddDocCommentApiArg = {
  pageId: number;
  docCommentCreate: DocCommentCreate;
};
export type ListDocBacklinksApiResponse =
  /** status 200 Successful Response */ DocBacklinksResponse;
export type ListDocBacklinksApiArg = {
  pageId: number;
};
export type UnarchiveDocPageApiResponse =
  /** status 200 Successful Response */ DocPageResponse;
export type UnarchiveDocPageApiArg = {
  pageId: number;
};
export type ListDocVersionsApiResponse =
  /** status 200 Successful Response */ DocVersionListResponse;
export type ListDocVersionsApiArg = {
  pageId: number;
};
export type GetDocVersionApiResponse =
  /** status 200 Successful Response */ DocVersionResponse;
export type GetDocVersionApiArg = {
  pageId: number;
  version: number;
};
export type SearchDocsApiResponse =
  /** status 200 Successful Response */ DocSearchResponse;
export type SearchDocsApiArg = {
  q: string;
  limit?: number;
};
export type ListDocTreeApiResponse =
  /** status 200 Successful Response */ DocTreeResponse;
export type ListDocTreeApiArg = void;
export type ListGithubDeliveriesApiResponse =
  /** status 200 Successful Response */ DeliveryRow[];
export type ListGithubDeliveriesApiArg = {
  limit?: number;
};
export type ResyncGithubApiResponse =
  /** status 200 Successful Response */ ResyncResponse;
export type ResyncGithubApiArg = {
  resyncRequest: ResyncRequest;
};
export type ResyncDbSchemaApiResponse =
  /** status 202 Successful Response */ DbSchemaStatus;
export type ResyncDbSchemaApiArg = void;
export type GetGithubStatusApiResponse =
  /** status 200 Successful Response */ GithubStatusResponse;
export type GetGithubStatusApiArg = void;
export type ListUnmappedAccountsApiResponse =
  /** status 200 Successful Response */ UnmappedAccountRow[];
export type ListUnmappedAccountsApiArg = void;
export type DismissUnmappedAccountApiResponse = unknown;
export type DismissUnmappedAccountApiArg = {
  accountId: number;
};
export type MapUnmappedAccountApiResponse =
  /** status 200 Successful Response */ UserResponse;
export type MapUnmappedAccountApiArg = {
  accountId: number;
  mapUnmappedRequest: MapUnmappedRequest;
};
export type AvailableTicketsApiResponse =
  /** status 200 Successful Response */ AvailableTicketsResponse;
export type AvailableTicketsApiArg = {
  /** One ticket area, e.g. FRONTEND */
  area?: string | null;
  /** A phase number such as 5 or 5.2 */
  phase?: string | null;
  limit?: number;
};
export type NextTicketsApiResponse =
  /** status 200 Successful Response */ NextTicketsResponse;
export type NextTicketsApiArg = {
  limit?: number;
};
export type GetMyWorkApiResponse =
  /** status 200 Successful Response */ MyWorkResponse;
export type GetMyWorkApiArg = void;
export type ListMeetingsApiResponse =
  /** status 200 Successful Response */ MeetingOccurrence[];
export type ListMeetingsApiArg = {
  /** YYYY-MM-DD (midnight in your zone) or an instant with Z or an offset */
  from?: string | null;
  /** YYYY-MM-DD (that day included) or an instant with Z or an offset */
  to?: string | null;
};
export type CreateMeetingApiResponse =
  /** status 201 Successful Response */ MeetingSeries;
export type CreateMeetingApiArg = {
  meetingCreate: MeetingCreate;
};
export type GetMeetingPrefsApiResponse =
  /** status 200 Successful Response */ MeetingPrefs;
export type GetMeetingPrefsApiArg = void;
export type PutMeetingPrefsApiResponse =
  /** status 200 Successful Response */ MeetingPrefs;
export type PutMeetingPrefsApiArg = {
  meetingPrefsPut: MeetingPrefsPut;
};
export type GetMeetingApiResponse =
  /** status 200 Successful Response */ MeetingSeries;
export type GetMeetingApiArg = {
  meetingId: number;
};
export type UpdateMeetingApiResponse =
  /** status 200 Successful Response */ MeetingEditResult;
export type UpdateMeetingApiArg = {
  meetingId: number;
  meetingPatch: MeetingPatch;
};
export type CancelMeetingApiResponse =
  /** status 200 Successful Response */ MeetingSeries;
export type CancelMeetingApiArg = {
  meetingId: number;
};
export type GetMeetingOccurrenceApiResponse =
  /** status 200 Successful Response */ MeetingOccurrenceDetail;
export type GetMeetingOccurrenceApiArg = {
  meetingId: number;
  occurrenceDate: string;
};
export type DeleteMeetingExceptionApiResponse =
  /** status 200 Successful Response */ MeetingOccurrenceDetail;
export type DeleteMeetingExceptionApiArg = {
  meetingId: number;
  occurrenceDate: string;
};
export type PutMeetingExceptionApiResponse =
  /** status 200 Successful Response */ MeetingOccurrenceDetail;
export type PutMeetingExceptionApiArg = {
  meetingId: number;
  occurrenceDate: string;
  exceptionPut: ExceptionPut;
};
export type CreateMeetingNotesApiResponse =
  /** status 200 Successful Response */ NotesResult;
export type CreateMeetingNotesApiArg = {
  meetingId: number;
  occurrenceDate: string;
};
export type DeleteMeetingRsvpApiResponse =
  /** status 200 Successful Response */ MeetingOccurrenceDetail;
export type DeleteMeetingRsvpApiArg = {
  meetingId: number;
  occurrenceDate: string;
};
export type PutMeetingRsvpApiResponse =
  /** status 200 Successful Response */ MeetingOccurrenceDetail;
export type PutMeetingRsvpApiArg = {
  meetingId: number;
  occurrenceDate: string;
  rsvpPut: RsvpPut;
};
export type ListTimezonesApiResponse =
  /** status 200 Successful Response */ TimezoneListResponse;
export type ListTimezonesApiArg = void;
export type ListPhasesApiResponse =
  /** status 200 Successful Response */ PhaseListResponse;
export type ListPhasesApiArg = {
  view?: "open" | "done" | "backlog" | "all";
  /** One ticket area, e.g. FULLSTACK */
  area?: string | null;
  /** Matches the number or the title, any case */
  q?: string | null;
};
export type CreatePhaseApiResponse =
  /** status 201 Successful Response */ PhaseDetail;
export type CreatePhaseApiArg = {
  phaseCreate: PhaseCreate;
};
export type DeletePhaseApiResponse = unknown;
export type DeletePhaseApiArg = {
  /** Phase number like 5, 5.2 or 999.4 */
  num: string;
};
export type GetPhaseApiResponse =
  /** status 200 Successful Response */ PhaseDetail;
export type GetPhaseApiArg = {
  /** Phase number like 5, 5.2 or 999.4 */
  num: string;
};
export type UpdatePhaseApiResponse =
  /** status 200 Successful Response */ PhaseDetail;
export type UpdatePhaseApiArg = {
  /** Phase number like 5, 5.2 or 999.4 */
  num: string;
  phasePatch: PhasePatch;
};
export type GetPhaseGraphApiResponse =
  /** status 200 Successful Response */ PhaseGraph;
export type GetPhaseGraphApiArg = {
  /** Phase number like 5, 5.2 or 999.4 */
  num: string;
};
export type GetMyReportApiResponse =
  /** status 200 Successful Response */ ReportResponse;
export type GetMyReportApiArg = {
  /** current | previous | 2026-W45 */
  cycle?: string;
};
export type GetTeamReportApiResponse =
  /** status 200 Successful Response */ TeamReportResponse;
export type GetTeamReportApiArg = {
  /** current | previous | 2026-W45 */
  cycle?: string;
};
export type CreateMissingDraftsApiResponse =
  /** status 200 Successful Response */ CreateDraftsResponse;
export type CreateMissingDraftsApiArg = {
  createDraftsRequest: CreateDraftsRequest;
};
export type PostTeamReportTelegramApiResponse =
  /** status 200 Successful Response */ TeamTelegramPostResponse;
export type PostTeamReportTelegramApiArg = {
  teamTelegramPostRequest: TeamTelegramPostRequest;
};
export type SaveReportApiResponse =
  /** status 200 Successful Response */ ReportResponse;
export type SaveReportApiArg = {
  reportId: number;
  reportSaveRequest: ReportSaveRequest;
};
export type RegenerateReportApiResponse =
  /** status 200 Successful Response */ ReportResponse;
export type RegenerateReportApiArg = {
  reportId: number;
  reportRegenerateRequest: ReportRegenerateRequest;
};
export type SubmitReportApiResponse =
  /** status 200 Successful Response */ ReportSubmitResponse;
export type SubmitReportApiArg = {
  reportId: number;
  reportSubmitRequest: ReportSubmitRequest;
};
export type GetRoadmapApiResponse =
  /** status 200 Successful Response */ RoadmapResponse;
export type GetRoadmapApiArg = void;
export type ImportRoadmapApiResponse =
  /** status 200 Successful Response */ ImportReport;
export type ImportRoadmapApiArg = {
  roadmapImportRequest: RoadmapImportRequest;
};
export type SpecProgressApiResponse =
  /** status 200 Successful Response */ SpecProgressResponse;
export type SpecProgressApiArg = void;
export type ListSystemJobsApiResponse =
  /** status 200 Successful Response */ JobState[];
export type ListSystemJobsApiArg = void;
export type GetTeamSettingsApiResponse =
  /** status 200 Successful Response */ TeamSettingsResponse;
export type GetTeamSettingsApiArg = void;
export type PatchTeamSettingsApiResponse =
  /** status 200 Successful Response */ TeamSettingsResponse;
export type PatchTeamSettingsApiArg = {
  teamSettingsPatch: TeamSettingsPatch;
};
export type TeamStatusApiResponse =
  /** status 200 Successful Response */ TeamStatusResponse;
export type TeamStatusApiArg = void;
export type DeleteTelegramLinkApiResponse = unknown;
export type DeleteTelegramLinkApiArg = void;
export type CreateTelegramLinkApiResponse =
  /** status 200 Successful Response */ TelegramLinkResponse;
export type CreateTelegramLinkApiArg = void;
export type GetTelegramMeApiResponse =
  /** status 200 Successful Response */ TelegramMeResponse;
export type GetTelegramMeApiArg = void;
export type SetTelegramNotifyApiResponse =
  /** status 200 Successful Response */ TelegramMeResponse;
export type SetTelegramNotifyApiArg = {
  telegramNotifyRequest: TelegramNotifyRequest;
};
export type DeleteTeamChatApiResponse = unknown;
export type DeleteTeamChatApiArg = void;
export type GetTeamChatApiResponse =
  /** status 200 Successful Response */ TeamChatResponse;
export type GetTeamChatApiArg = void;
export type CreateTeamChatTokenApiResponse =
  /** status 200 Successful Response */ TeamChatTokenResponse;
export type CreateTeamChatTokenApiArg = void;
export type GetTicketDevelopmentApiResponse =
  /** status 200 Successful Response */ DevelopmentResponse;
export type GetTicketDevelopmentApiArg = {
  /** Ticket key like UL-42, or the bare number */
  ticketRef: string;
};
export type TakeTicketApiResponse =
  /** status 200 Successful Response */ TicketWriteResponse;
export type TakeTicketApiArg = {
  /** Ticket key like UL-42, or the bare number */
  ticketRef: string;
};
export type GetTzOverviewApiResponse =
  /** status 200 Successful Response */ TzOverview;
export type GetTzOverviewApiArg = {
  scope?: "required" | "all";
};
export type ImportTzApiResponse =
  /** status 200 Successful Response */ TzImportReport;
export type ImportTzApiArg = {
  tzImportRequest: TzImportRequest;
};
export type ListTzItemsApiResponse =
  /** status 200 Successful Response */ TzItemList;
export type ListTzItemsApiArg = {
  scope?: "required" | "all";
  /** A section code like CHAT, any case */
  section?: string | null;
  status?: ("NOT_STARTED" | "IN_PROGRESS" | "DONE" | "DROPPED") | null;
  uncovered?: boolean;
  differs?: boolean;
  /** Matches the code or the text, any case */
  q?: string | null;
};
export type GetTzItemApiResponse =
  /** status 200 Successful Response */ TzItemRow;
export type GetTzItemApiArg = {
  code: string;
};
export type UpdateTzItemApiResponse =
  /** status 200 Successful Response */ TzItemRow;
export type UpdateTzItemApiArg = {
  code: string;
  tzItemPatch: TzItemPatch;
};
export type ListUsersApiResponse =
  /** status 200 Successful Response */ UserResponse[];
export type ListUsersApiArg = void;
export type CreateUserApiResponse =
  /** status 201 Successful Response */ TemporaryPasswordResponse;
export type CreateUserApiArg = {
  userCreateRequest: UserCreateRequest;
};
export type DeactivateUserApiResponse = unknown;
export type DeactivateUserApiArg = {
  userId: number;
};
export type GetUserApiResponse =
  /** status 200 Successful Response */ UserResponse;
export type GetUserApiArg = {
  userId: number;
};
export type PatchUserApiResponse =
  /** status 200 Successful Response */ UserPatchResponse;
export type PatchUserApiArg = {
  userId: number;
  userPatchRequest: UserPatchRequest;
};
export type CreateLoginLinkApiResponse =
  /** status 200 Successful Response */ LoginLinkResponse;
export type CreateLoginLinkApiArg = {
  userId: number;
};
export type ReactivateUserApiResponse =
  /** status 200 Successful Response */ UserResponse;
export type ReactivateUserApiArg = {
  userId: number;
};
export type ResetPasswordApiResponse =
  /** status 200 Successful Response */ TemporaryPasswordResponse;
export type ResetPasswordApiArg = {
  userId: number;
};
export type SetUserRoleApiResponse =
  /** status 200 Successful Response */ UserResponse;
export type SetUserRoleApiArg = {
  userId: number;
  roleChangeRequest: RoleChangeRequest;
};
export type GetWipApiResponse =
  /** status 200 Successful Response */ WipResponse;
export type GetWipApiArg = void;
export type MeetingPrefs = {
  quiet_bypass: boolean;
  quiet_hours: string | null;
  remind_15m: boolean;
  remind_24h: boolean;
};
export type UserResponse = {
  avatar_color?: string | null;
  can_assign?: boolean;
  email?: string | null;
  email_verified?: boolean | null;
  github_linked?: boolean;
  github_login?: string | null;
  id: number;
  is_active: boolean;
  meeting_prefs?: MeetingPrefs | null;
  must_change_password: boolean;
  name: string;
  role: string;
  self_registered_at?: string | null;
  telegram_handle?: string | null;
  telegram_linked?: boolean;
  timezone: string;
  timezone_is_default: boolean;
  username: string;
};
export type LoginResponse = {
  access_token: string;
  expires_in: number;
  token_type?: string;
  user: UserResponse;
};
export type ValidationError = {
  ctx?: object;
  input?: any;
  loc: (string | number)[];
  msg: string;
  type: string;
};
export type HttpValidationError = {
  code: string;
  detail: string;
  errors?: ValidationError[];
};
export type ChangePasswordRequest = {
  current_password?: string | null;
  new_password: string;
};
export type EmailLinkAccepted = {
  message: string;
};
export type EmailLinkRequest = {
  email: string;
};
export type EmailLinkCodeRequest = {
  code: string;
  email: string;
};
export type EmailLinkConsumeRequest = {
  token: string;
};
export type LoginRequest = {
  password: string;
  username: string;
};
export type AuthOptionsResponse = {
  email_login: boolean;
  password_login?: boolean;
  registration: boolean;
};
export type RefreshResponse = {
  access_token: string;
  expires_in: number;
  token_type?: string;
};
export type RegisterRequest = {
  email: string;
  github_login: string;
  name: string;
  password: string;
  telegram_handle: string;
  timezone?: string | null;
  username: string;
};
export type VerifyEmailResponse = {
  email_verified: boolean;
};
export type VerifyEmailRequest = {
  token: string;
};
export type VerifyResendAccepted = {
  message: string;
};
export type CalendarFeedStatus = {
  active: boolean;
  created_at: string | null;
  last_fetched_at: string | null;
};
export type CalendarFeedCreated = {
  created_at: string;
  url: string;
  webcal_url: string;
};
export type CycleResponse = {
  closed_at: string | null;
  ends_at: string;
  first_day: string;
  id: number;
  is_current: boolean;
  is_next: boolean;
  iso_week: number;
  iso_year: number;
  key: string;
  last_day: string;
  starts_at: string;
  status: string;
  summary: {
    [key: string]: any;
  } | null;
};
export type CycleListResponse = {
  items: CycleResponse[];
};
export type CycleCounts = {
  done: number;
  tickets: number;
  unassigned: number;
};
export type DependencyRef = {
  closed: boolean;
  id: number;
  key: string;
  status: string;
  title: string;
};
export type TicketDependencies = {
  blocked_by?: string[];
  blocks?: DependencyRef[];
  needs?: DependencyRef[];
  ready?: boolean;
};
export type DocLink = {
  anchor: string | null;
  exists: boolean;
  page_title: string | null;
  path: string;
  section_heading: string | null;
};
export type PhaseRef = {
  id: number;
  num: string;
  title: string;
};
export type PrSummary = {
  ci: "none" | "pending" | "success" | "failure";
  count: number;
  review: "none" | "review_required" | "approved" | "changes_requested";
  state: "open" | "draft" | "merged" | "closed";
};
export type TicketReadiness = {
  blocked_by?: string[];
  blocks_count?: number;
  ready?: boolean;
};
export type TicketTzItem = {
  code: string;
  section: string;
  status: string;
  text: string;
};
export type TicketResponse = {
  added_mid_cycle?: boolean;
  area: string;
  assignees: number[];
  body_md: string;
  branch_name: string;
  carry_count?: number;
  closed_at: string | null;
  created_at: string;
  cycle_key?: string | null;
  dependencies?: TicketDependencies | null;
  depends_on?: string[];
  doc_links?: DocLink[];
  due_date: string | null;
  id: number;
  key: string;
  labels: string[];
  phase?: PhaseRef | null;
  pr?: PrSummary | null;
  priority: string;
  readiness?: TicketReadiness;
  reporter_id: number;
  status: string;
  title: string;
  type: string;
  tz_items?: TicketTzItem[];
  tz_refs?: string[];
  updated_at: string;
};
export type CycleDetailResponse = {
  counts: CycleCounts;
  cycle: CycleResponse;
  tickets: TicketResponse[];
};
export type CloseCycleResponse = {
  already_closed: boolean;
  applied: boolean;
  cycle: CycleResponse;
  finished: number;
  successor_key: string | null;
  summary: {
    [key: string]: any;
  } | null;
  to_carry: number;
};
export type CloseCycleRequest = {
  confirm?: boolean;
};
export type CycleHistoryRow = {
  added_at: string;
  added_mid_cycle: boolean;
  assignees: number[];
  carried_to: string | null;
  key: string;
  outcome: string | null;
  removed_at: string | null;
  status: string;
  ticket_id: number;
  title: string;
};
export type CycleHistoryResponse = {
  added_mid_cycle: CycleHistoryRow[];
  cycle: CycleResponse;
  done: CycleHistoryRow[];
  planned: CycleHistoryRow[];
  removed: CycleHistoryRow[];
  slipped: CycleHistoryRow[];
  summary: {
    [key: string]: any;
  } | null;
};
export type PlanItem = {
  action: "add" | "remove" | "skip";
  key: string;
  reason: string | null;
  ticket_id: number | null;
  title: string | null;
};
export type PlanResponse = {
  added: number;
  applied: boolean;
  cycle: CycleResponse;
  items: PlanItem[];
  removed: number;
  skipped: number;
};
export type PlanRequest = {
  add?: (string | number)[];
  apply?: boolean;
  remove?: (string | number)[];
};
export type UnassignedResponse = {
  cycle: CycleResponse;
  items: TicketResponse[];
};
export type DailyPostTicket = {
  id: number;
  key: string;
  section: string;
  status: string;
  title: string;
};
export type DailyUser = {
  avatar_color: string | null;
  id: number;
  name: string;
  username: string;
};
export type DailyPost = {
  blocker: string;
  day: string;
  help: string;
  id: number;
  on_time: boolean;
  posted_at: string;
  progress: string;
  revision: number;
  tickets: DailyPostTicket[];
  updated_at: string;
  user: DailyUser;
};
export type DailyDayPerson = {
  post: DailyPost | null;
  user: DailyUser;
};
export type DailyDayResponse = {
  day: string;
  due_at: string;
  expected: number;
  people: DailyDayPerson[];
  posted: number;
  today: string;
  tz: string;
};
export type DailyHistoryResponse = {
  from_day: string;
  older: boolean;
  posts: DailyPost[];
  to_day: string;
  user: DailyUser | null;
};
export type MyDailyResponse = {
  day: string;
  due_at: string;
  post: DailyPost | null;
  revision: number | null;
  tz: string;
};
export type DailyPut = {
  blocker?: string | null;
  help?: string | null;
  progress?: string | null;
  revision?: number | null;
};
export type DocAuthor = {
  id: number;
  name: string;
  username: string;
};
export type DocCommentResponse = {
  author: DocAuthor;
  body_md: string;
  created_at: string;
  edited: boolean;
  id: number;
  page_id: number;
  updated_at: string;
};
export type DocCommentPatch = {
  body_md: string;
};
export type DocSectionRef = {
  anchor: string;
  heading: string;
  level: number;
};
export type DocRef = {
  path: string;
  title: string;
};
export type DocPageResponse = {
  archived: boolean;
  archived_at: string | null;
  author: DocAuthor | null;
  body_md: string;
  id: number;
  kind: string;
  path: string;
  revision: number;
  sections: DocSectionRef[];
  source: string;
  spec_labels: string[];
  status: string | null;
  superseded_by: DocRef | null;
  supersedes: DocRef[];
  title: string;
  updated_at: string;
  version: number;
  visibility: string;
};
export type DocCreateRequest = {
  body_md: string;
  change_note?: string | null;
  path: string;
  spec_labels?: string[];
  status?: string | null;
  superseded_by?: string | null;
  title: string;
  visibility?: string;
};
export type DocSaveResponse = {
  changed: boolean;
  page: DocPageResponse;
};
export type DocSaveRequest = {
  body_md?: string | null;
  change_note?: string | null;
  revision: number;
  spec_labels?: string[] | null;
  status?: string | null;
  superseded_by?: string | null;
  title?: string | null;
  visibility?: string | null;
};
export type DocCommentListResponse = {
  items: DocCommentResponse[];
};
export type DocCommentCreate = {
  body_md: string;
};
export type DocBacklink = {
  id: number;
  key: string;
  title: string;
};
export type DocBacklinksResponse = {
  items: DocBacklink[];
};
export type DocVersionRow = {
  author: DocAuthor | null;
  change_note: string | null;
  created_at: string;
  source_ref: string | null;
  status: string | null;
  title: string;
  version: number;
  visibility: string;
};
export type DocVersionListResponse = {
  current_version: number;
  page_id: number;
  path: string;
  title: string;
  versions: DocVersionRow[];
};
export type DocVersionResponse = {
  author: DocAuthor | null;
  body_md: string;
  change_note: string | null;
  created_at: string;
  current_version: number;
  kind: string;
  page_id: number;
  path: string;
  sections: DocSectionRef[];
  source: string;
  source_ref: string | null;
  spec_labels: string[];
  status: string | null;
  superseded_by: DocRef | null;
  title: string;
  version: number;
  visibility: string;
};
export type DocSearchHit = {
  anchor: string;
  heading: string;
  page_title: string;
  path: string;
  snippet: string;
  visibility: string;
};
export type DocSearchResponse = {
  hits: DocSearchHit[];
  q: string;
};
export type DocTreeRow = {
  kind: string;
  path: string;
  position: number;
  source: string;
  spec_labels: string[];
  status: string | null;
  title: string;
  visibility: string;
};
export type DocTreeResponse = {
  pages: DocTreeRow[];
};
export type DeliveryRow = {
  action: string | null;
  delivery_id: string;
  error: string | null;
  event: string;
  processed_at: string | null;
  received_at: string;
  repo: string | null;
  status: "pending" | "done" | "failed" | "ignored";
};
export type ResyncHeld = {
  key: string;
  status: string;
};
export type ResyncMove = {
  from_status: string;
  key: string;
  to_status: string;
};
export type ResyncResponse = {
  held: ResyncHeld[];
  incomplete: boolean;
  mode: "fetched" | "recompute_only";
  moved: ResyncMove[];
  tickets_checked: number;
  tickets_failed: number;
  tickets_moved: number;
};
export type ResyncRequest = {
  ticket?: string | null;
};
export type DbSchemaStatus = {
  branch: string | null;
  checked_at: string | null;
  commit_at: string | null;
  commit_sha: string | null;
  enabled: boolean;
  error:
    | (
        | "schema_not_found"
        | "schema_too_large"
        | "schema_not_text"
        | "github_rate_limited"
        | "github_token_rejected"
        | "github_unavailable"
        | "page_path_taken"
        | "schema_page_too_long"
        | "internal_error"
      )
    | null;
  ok_at: string | null;
  outcome: ("updated" | "unchanged" | "error") | null;
  page_path: string;
  path: string | null;
  pending: boolean;
  repo: string | null;
  requested_at: string | null;
};
export type EmailOutboxStatus = {
  backend: "resend" | "console" | "disabled";
  failed_24h: number;
  pending: number;
  sent_24h: number;
};
export type LastDelivery = {
  action: string | null;
  event: string;
  received_at: string;
};
export type QueueCounts = {
  failed: number;
  pending: number;
};
export type TelegramOutboxStatus = {
  enabled: boolean;
  failed_24h: number;
  linked_users: number;
  pending: number;
  sent_24h: number;
  team_chat_bound: boolean;
};
export type WorkerHealth = {
  age_seconds: number | null;
  last_tick_ok: boolean | null;
};
export type GithubStatusResponse = {
  db_schema: DbSchemaStatus;
  email: EmailOutboxStatus;
  last_delivery: LastDelivery | null;
  org: string;
  queue: QueueCounts;
  sweep_configured: boolean;
  telegram: TelegramOutboxStatus;
  token_configured: boolean;
  unmapped_count: number;
  webhook_configured: boolean;
  worker: WorkerHealth;
};
export type UnmappedSuggestion = {
  github_login: string | null;
  name: string;
  user_id: number;
  username: string;
};
export type UnmappedAccountRow = {
  id: number;
  last_seen: string;
  login: string;
  sample_ref: string | null;
  suggestions: UnmappedSuggestion[];
};
export type MapUnmappedRequest = {
  user_id: number;
};
export type NextPhaseRef = {
  num: string;
  started: boolean;
  title: string;
  track: string;
};
export type AvailableTicketRow = {
  area: string;
  assigned_to_me: boolean;
  assignee_ids: number[];
  assignees: string[];
  blocks_count: number;
  depends_on: string[];
  id: number;
  in_current_cycle: boolean;
  key: string;
  labels: string[];
  phase: NextPhaseRef;
  priority: string;
  status: string;
  title: string;
};
export type AvailableTicketsResponse = {
  cycle_key: string;
  tickets: AvailableTicketRow[];
  total: number;
};
export type HistoryEntry = {
  tickets: number;
  value: string;
};
export type NextHistory = {
  areas: HistoryEntry[];
  labels: HistoryEntry[];
  tickets: number;
};
export type OpenWorkRow = {
  id: number;
  key: string;
  priority: string;
  status: string;
  title: string;
};
export type SuggestionReason = {
  code: string;
  matched: string[];
  points: number;
  text: string;
};
export type SuggestionRow = {
  area: string;
  assigned_to_me: boolean;
  assignee_ids: number[];
  assignees: string[];
  blocks_count: number;
  depends_on: string[];
  id: number;
  in_current_cycle: boolean;
  key: string;
  labels: string[];
  matched: string[];
  phase: NextPhaseRef;
  priority: string;
  reasons: SuggestionReason[];
  score: number;
  status: string;
  title: string;
  why: string;
};
export type UpNextRow = {
  after: string[];
  area: string;
  id: number;
  key: string;
  phase: NextPhaseRef;
  priority: string;
  status: string;
  title: string;
};
export type PersonWipState = {
  count: number;
  limit: number;
  over: boolean;
};
export type NextTicketsResponse = {
  advice: string;
  available_total: number;
  cycle_key: string;
  history: NextHistory;
  in_progress: OpenWorkRow[];
  suggestions: SuggestionRow[];
  up_next: UpNextRow[];
  wip: PersonWipState;
};
export type ReportCycleInfo = {
  first_day: string;
  key: string;
  last_day: string;
};
export type CycleProgress = {
  done: number;
  first_day: string;
  key: string;
  last_day: string;
  total: number;
};
export type MyReportStatus = {
  cycle_key: string;
  status: string;
  submitted_at: string | null;
  updated_at: string | null;
};
export type GitAuthor = {
  login: string | null;
  name: string | null;
  user_id: number | null;
};
export type TeamPr = {
  author: GitAuthor;
  ci_state: "none" | "pending" | "success" | "failure";
  head_ref: string;
  number: number;
  repo: string;
  repo_name: string;
  requested_on?: string | null;
  review_state: "none" | "review_required" | "approved" | "changes_requested";
  state: "open" | "draft";
  ticket_keys: string[];
  title: string | null;
  updated_at: string;
  url: string | null;
  waiting_days?: number | null;
};
export type DailyBlockerRef = {
  day: string;
  user_id: number;
  user_name: string;
};
export type TeamTicket = {
  daily_blocker?: DailyBlockerRef | null;
  id: number;
  key: string;
  priority: string;
  reasons?: ("age" | "daily_blocker")[];
  status: string;
  stuck_days: number | null;
  title: string;
};
export type MyWorkGroup = {
  status: string;
  tickets: TeamTicket[];
};
export type MentionActor = {
  name: string;
  username: string;
};
export type MentionRow = {
  actor: MentionActor | null;
  created_at: string;
  day: string;
  excerpt: string;
  notification_id: number;
  ticket_id: number;
  ticket_key: string;
  title: string;
};
export type WipLimits = {
  blocked_extra: number;
  person: number;
  person_with_blocked: number;
  review: number;
};
export type ReviewWipOut = {
  count: number;
  full: boolean;
  limit: number;
  over: boolean;
};
export type MyWip = {
  limits: WipLimits;
  me: PersonWipState;
  review: ReviewWipOut;
};
export type MyWorkResponse = {
  cycle: ReportCycleInfo;
  cycle_progress: CycleProgress;
  report: MyReportStatus;
  reviews?: TeamPr[];
  this_week: MyWorkGroup[];
  today: string;
  waiting_on_you: MentionRow[];
  wip: MyWip;
};
export type RsvpCounts = {
  cant: number;
  going: number;
  maybe: number;
  none: number;
};
export type MeetingOccurrence = {
  call_url: string | null;
  doc_path: string | null;
  duration_min: number;
  end: string;
  is_attendee: boolean;
  kind: string;
  meeting_id: number;
  moved_from: string | null;
  my_reason: string | null;
  my_rsvp: string | null;
  notes_path: string | null;
  occurrence_date: string;
  recurrence: string;
  rsvp_counts: RsvpCounts;
  series_cancelled: boolean;
  start: string;
  start_local: string;
  status: string;
  title: string;
  tz: string;
};
export type MeetingPerson = {
  avatar_color: string | null;
  id: number;
  name: string;
  username: string;
};
export type MeetingSeries = {
  agenda_md: string;
  attendees: MeetingPerson[];
  audience: string;
  call_url: string | null;
  cancelled_at: string | null;
  cancelled_by: MeetingPerson | null;
  created_at: string;
  doc_path: string | null;
  duration_min: number;
  id: number;
  kind: string;
  next_occurrences: MeetingOccurrence[];
  organizer: MeetingPerson;
  recurrence: string;
  revision: number;
  start_local: string;
  title: string;
  tz: string;
  until_date: string | null;
  updated_at: string;
};
export type MeetingCreate = {
  agenda_md?: string | null;
  attendee_ids?: number[] | null;
  audience?: string | null;
  call_url?: string | null;
  doc_path?: string | null;
  duration_min?: number | null;
  kind?: string | null;
  recurrence?: string | null;
  /** YYYY-MM-DDTHH:MM in `tz` */
  start_local?: string | null;
  title?: string | null;
  tz?: string | null;
  /** YYYY-MM-DD, inclusive */
  until_date?: string | null;
};
export type MeetingPrefsPut = {
  quiet_bypass?: boolean | null;
  remind_15m?: boolean | null;
  remind_24h?: boolean | null;
};
export type Orphaned = {
  exceptions: number;
  rsvps: number;
};
export type MeetingEditResult = {
  meeting: MeetingSeries;
  orphaned: Orphaned;
};
export type MeetingPatch = {
  agenda_md?: string | null;
  attendee_ids?: number[] | null;
  audience?: string | null;
  call_url?: string | null;
  doc_path?: string | null;
  duration_min?: number | null;
  kind?: string | null;
  recurrence?: string | null;
  revision?: number | null;
  /** YYYY-MM-DDTHH:MM in `tz` */
  start_local?: string | null;
  title?: string | null;
  tz?: string | null;
  /** YYYY-MM-DD, inclusive */
  until_date?: string | null;
};
export type OccurrenceAttendee = {
  reason: string | null;
  response: string | null;
  user: MeetingPerson;
};
export type MeetingOccurrenceDetail = {
  agenda_md: string;
  attendees: OccurrenceAttendee[];
  audience: string;
  call_url: string | null;
  cancelled_at: string | null;
  cancelled_by: MeetingPerson | null;
  doc_path: string | null;
  duration_min: number;
  end: string;
  is_attendee: boolean;
  kind: string;
  meeting_id: number;
  moved_from: string | null;
  my_reason: string | null;
  my_rsvp: string | null;
  notes_path: string | null;
  occurrence_date: string;
  organizer: MeetingPerson;
  recurrence: string;
  revision: number;
  rsvp_counts: RsvpCounts;
  series_cancelled: boolean;
  start: string;
  start_local: string;
  status: string;
  title: string;
  tz: string;
  until_date: string | null;
};
export type ExceptionPut = {
  /** skip | move */
  action?: string | null;
  duration_min?: number | null;
  /** YYYY-MM-DDTHH:MM in `tz` */
  start_local?: string | null;
};
export type NotesResult = {
  created: boolean;
  notes_path: string;
};
export type RsvpPut = {
  reason?: string | null;
  /** going | maybe | cant */
  response?: string | null;
};
export type TimezoneOption = {
  name: string;
  utc_offset_minutes: number;
};
export type TimezoneListResponse = {
  team_timezone: string;
  zones: TimezoneOption[];
};
export type PhaseLinkRef = {
  num: string;
  status: string;
  title: string;
};
export type PhaseProgress = {
  by_status: {
    [key: string]: number;
  };
  done: number;
  open_tickets: number;
  total: number;
};
export type PhaseTrack = {
  days_left: number | null;
  expected_done: number | null;
  expected_pct: number | null;
  state: "no_dates" | "upcoming" | "on_track" | "behind" | "overdue" | "done";
};
export type PhaseRow = {
  area: string;
  blocks: PhaseLinkRef[];
  closed_at: string | null;
  depends_on: PhaseLinkRef[];
  due_date: string | null;
  id: number;
  is_backlog: boolean;
  notes_md: string | null;
  num: string;
  optional: boolean;
  progress: PhaseProgress;
  ready: boolean;
  revision: number;
  schedule: string | null;
  scope: string[];
  spec_labels: string[];
  start_date: string | null;
  status: string;
  theme: string | null;
  title: string;
  track: PhaseTrack;
};
export type PhaseListResponse = {
  phases: PhaseRow[];
};
export type PhaseDetail = {
  area: string;
  blocks: PhaseLinkRef[];
  closed_at: string | null;
  created_at: string;
  depends_on: PhaseLinkRef[];
  due_date: string | null;
  goal: string;
  id: number;
  is_backlog: boolean;
  notes_md: string | null;
  num: string;
  optional: boolean;
  progress: PhaseProgress;
  ready: boolean;
  revision: number;
  schedule: string | null;
  scope: string[];
  spec_labels: string[];
  start_date: string | null;
  status: string;
  success_criteria: string[];
  theme: string | null;
  tickets: TicketResponse[];
  title: string;
  track: PhaseTrack;
  updated_at: string;
};
export type PhaseCreate = {
  area: string;
  depends_on?: string[];
  due_date?: string | null;
  goal?: string;
  notes_md?: string | null;
  num: string;
  optional?: boolean;
  schedule?: string | null;
  spec_labels?: string[];
  start_date?: string | null;
  status?: string;
  success_criteria?: string[];
  title: string;
};
export type PhasePatch = {
  area?: string | null;
  depends_on?: string[] | null;
  due_date?: string | null;
  goal?: string | null;
  notes_md?: string | null;
  num?: string | null;
  optional?: boolean | null;
  revision?: number | null;
  schedule?: string | null;
  spec_labels?: string[] | null;
  start_date?: string | null;
  status?: string | null;
  success_criteria?: string[] | null;
  title?: string | null;
};
export type PhaseGraphOutside = {
  closed: boolean;
  id: number;
  key: string;
  needed_by: string[];
  needs: string[];
  status: string;
  title: string;
};
export type PhaseGraphTicket = {
  depth: number;
  id: number;
  key: string;
  needs: string[];
  needs_outside: string[];
  readiness: TicketReadiness;
  status: string;
  title: string;
};
export type PhaseGraph = {
  levels: string[][];
  num: string;
  outside: PhaseGraphOutside[];
  tickets: PhaseGraphTicket[];
};
export type TicketRef = {
  key: string;
  title: string;
};
export type DailyHintOut = {
  day: string;
  text: string;
  tickets: string[];
};
export type GithubHint = {
  text: string;
  url: string | null;
};
export type ReportSubmission = {
  done: string;
  planned: string;
  problems: string;
  rendered_text: string;
  submitted_at: string;
  version: number;
};
export type ReportResponse = {
  blocked_hints: TicketRef[];
  cycle: ReportCycleInfo;
  daily_hints: DailyHintOut[];
  done: string;
  editable: boolean;
  generated_at: string | null;
  github_hints: GithubHint[];
  id: number | null;
  latest_submission: ReportSubmission | null;
  planned: string;
  problems: string;
  problems_hint: string;
  revision: number;
  status: "not_started" | "draft" | "submitted" | "edited_after_submit";
  submitted_at: string | null;
  updated_at: string | null;
  week: "current" | "previous" | "past";
};
export type MissingMember = {
  avatar_color: string | null;
  has_draft: boolean;
  id: number;
  name: string;
  username: string;
};
export type TeamReportResponse = {
  cycle: ReportCycleInfo;
  editable: boolean;
  expected: number;
  missing: MissingMember[];
  submitted: number;
  team_text: string;
  week: "current" | "previous" | "past";
};
export type CreateDraftsResponse = {
  created: number;
};
export type CreateDraftsRequest = {
  cycle?: string;
};
export type TelegramPartPreview = {
  chars: number;
  text: string;
};
export type PostedInfo = {
  chat_title?: string | null;
  posted_at: string;
  posted_by: string | null;
};
export type TeamTelegramPostResponse = {
  applied: boolean;
  binding_gen: number;
  chat_title: string | null;
  cycle_key: string;
  expected: number;
  parts?: TelegramPartPreview[];
  posted?: PostedInfo | null;
  queued?: number;
  submitted: number;
  text_sha256: string;
  unknown_parts?: number[];
};
export type TeamTelegramPostRequest = {
  binding_gen?: number | null;
  confirm?: boolean;
  cycle?: string;
  text_sha256?: string | null;
};
export type ReportSaveRequest = {
  done: string;
  planned: string;
  problems: string;
  revision: number;
};
export type ReportRegenerateRequest = {
  revision: number;
};
export type ReportSubmitResponse = {
  applied: boolean;
  rendered_text: string;
  revision: number;
  submitted_at: string | null;
  ticket_refs: TicketRef[];
  version: number | null;
};
export type ReportSubmitRequest = {
  confirm?: boolean;
  done: string;
  planned: string;
  problems: string;
  revision: number;
};
export type RoadmapCounts = {
  DONE: number;
  IN_PROGRESS: number;
  TODO: number;
  backlog: number;
};
export type ProjectTickets = {
  by_status: {
    [key: string]: number;
  };
  done: number;
  in_progress: number;
  remaining: number;
  total: number;
  wontfix: number;
};
export type RoadmapTrack = {
  done: number;
  due_date: string | null;
  expected_done: number;
  phases: {
    [key: string]: number;
  };
  start_date: string | null;
  state: "no_dates" | "on_track" | "behind" | "overdue" | "done";
  today: string;
  total: number;
};
export type RoadmapResponse = {
  backlog: PhaseRow[];
  counts: RoadmapCounts;
  open: PhaseRow[];
  recently_closed: PhaseRow[];
  tickets: ProjectTickets;
  track: RoadmapTrack;
};
export type ImportPhaseCounts = {
  create: number;
  deleted_skipped?: number;
  differs: number;
  num_taken?: number;
  unchanged: number;
};
export type KeyRange = {
  first: string;
  last: string;
};
export type ImportLinkRow = {
  depends_on: string;
  phase: string;
};
export type ImportLinkSkip = {
  depends_on: string;
  path?: string[] | null;
  phase: string;
  reason: "existing_phase" | "skipped_phase" | "would_loop";
};
export type ImportPhaseRow = {
  action: "create" | "unchanged" | "differs" | "deleted_skipped" | "num_taken";
  fields: string[];
  is_backlog: boolean;
  num: string;
  title: string;
  tracker_num?: string | null;
};
export type ImportTicketRow = {
  action: "create" | "exists" | "deleted_skipped" | "phase_skipped";
  key: string | null;
  phase: string;
  status: string | null;
  title: string;
};
export type ImportTicketCounts = {
  create: number;
  create_backlog: number;
  create_todo: number;
  deleted_skipped: number;
  exists: number;
  phase_skipped?: number;
};
export type ImportReport = {
  applied: boolean;
  backlog: ImportPhaseCounts;
  created_keys: KeyRange | null;
  link_rows?: ImportLinkRow[];
  links_add: number;
  links_skipped?: ImportLinkSkip[];
  phase_rows: ImportPhaseRow[];
  phases: ImportPhaseCounts;
  ticket_rows: ImportTicketRow[];
  tickets: ImportTicketCounts;
  warnings: string[];
};
export type RoadmapImportRequest = {
  apply?: boolean;
  document: object;
};
export type SpecDocRef = {
  kind: string;
  path: string;
  status?: string | null;
  title: string;
};
export type SpecProgressRow = {
  closed: number;
  docs?: SpecDocRef[];
  label: string;
  total: number;
};
export type SpecProgressResponse = {
  items: SpecProgressRow[];
};
export type JobRun = {
  attempts: number;
  error: string | null;
  finished_at: string | null;
  period_key: string;
  started_at: string;
  status: "running" | "done" | "failed";
};
export type JobState = {
  enabled: boolean;
  job: string;
  last_run: JobRun | null;
  off_reason: ("needs_token" | "needs_token_and_hook" | "turned_off") | null;
};
export type TeamSettingsWip = {
  blocked_extra: number;
  person_limit: number;
  review_limit: number;
};
export type UserRef = {
  id: number;
  name: string;
};
export type TeamSettingsChangeOut = {
  changed_at: string;
  changed_by: UserRef;
  field: string;
  id: number;
  new_value: number | null;
  old_value: number | null;
  subject_user: UserRef | null;
};
export type TeamSettingsOverridden = {
  blocked_extra: boolean;
  person_limit: boolean;
  review_limit: boolean;
};
export type TeamSettingsOverrideOut = {
  name: string;
  person_limit: number;
  updated_at: string;
  updated_by: UserRef | null;
  user_id: number;
};
export type TeamSettingsResponse = {
  defaults: TeamSettingsWip;
  history: TeamSettingsChangeOut[];
  overridden: TeamSettingsOverridden;
  overrides: TeamSettingsOverrideOut[];
  revision: number;
  updated_at: string | null;
  updated_by: UserRef | null;
  wip: TeamSettingsWip;
};
export type TeamSettingsPatch = {
  overrides?: {
    person_limit: number | null;
    user_id: number;
  }[];
  revision?: number;
  wip?: {
    blocked_extra?: number | null;
    person_limit?: number | null;
    review_limit?: number | null;
  };
};
export type TeamDaily = {
  day: string;
  due_at: string;
  expected: number;
  posted: number;
  tz: string;
};
export type PersonDaily = {
  on_time: boolean | null;
  posted: boolean;
  posted_at: string | null;
};
export type TeamPerson = {
  avatar_color: string | null;
  blocked: TeamTicket[];
  current: TeamTicket[];
  daily: PersonDaily;
  free: boolean;
  id: number;
  in_review: TeamTicket[];
  last_active_on: string | null;
  name: string;
  open_prs?: TeamPr[];
  suggested_next: TeamTicket | null;
  username: string;
  wip: PersonWipState;
};
export type TeamAssignee = {
  name: string;
  username: string;
};
export type StuckTicket = {
  assignees: TeamAssignee[];
  daily_blocker?: DailyBlockerRef | null;
  id: number;
  key: string;
  last_status_change_on: string;
  reasons?: ("age" | "daily_blocker")[];
  status: string;
  stuck_days: number;
  title: string;
};
export type TeamWip = {
  limits: WipLimits;
  review: ReviewWipOut;
};
export type TeamStatusResponse = {
  cycle: ReportCycleInfo;
  cycle_progress: CycleProgress;
  daily: TeamDaily;
  people: TeamPerson[];
  prs_waiting_review?: TeamPr[];
  stuck: StuckTicket[];
  stuck_after_days: number;
  today: string;
  wip: TeamWip;
};
export type TelegramLinkResponse = {
  expires_at: string;
  url: string;
};
export type QuietHours = {
  end: string;
  label: string;
  start: string;
  tz: string;
};
export type TelegramMeResponse = {
  bot_username: string | null;
  enabled: boolean;
  handle_mismatch: boolean;
  linked: boolean;
  linked_at: string | null;
  notify: boolean;
  quiet_hours: QuietHours | null;
  telegram_handle: string | null;
  telegram_username: string | null;
};
export type TelegramNotifyRequest = {
  enabled: boolean;
};
export type TeamChatResponse = {
  bound: boolean;
  bound_at: string | null;
  bound_by: string | null;
  broken: boolean;
  chat_title: string | null;
  enabled: boolean;
  last_error: string | null;
  thread: boolean;
};
export type TeamChatTokenResponse = {
  command: string;
  expires_at: string;
  startgroup_url: string;
};
export type DevBranch = {
  author: GitAuthor;
  drives: boolean;
  exists: boolean;
  id: number;
  ref: string;
  repo: string;
  repo_name: string;
  updated_at: string;
  url: string;
};
export type DevPullRequest = {
  author: GitAuthor;
  base_ref: string | null;
  ci_state: "none" | "pending" | "success" | "failure";
  default_branch: string | null;
  draft: boolean;
  drives: boolean;
  head_ref: string;
  id: number;
  is_revert: boolean;
  merged_into_default: boolean;
  number: number;
  repo: string;
  repo_name: string;
  review_state: "none" | "review_required" | "approved" | "changes_requested";
  source: "webhook" | "reconcile" | "manual";
  state: "open" | "closed" | "merged" | "unknown";
  title: string | null;
  updated_at: string;
  url: string | null;
};
export type DevelopmentResponse = {
  branches: DevBranch[];
  pull_requests: DevPullRequest[];
  ticket_key: string;
};
export type WipWarning = {
  count: number;
  kind: "person" | "review";
  limit: number;
  name?: string | null;
  user_id?: number | null;
};
export type TicketWriteResponse = {
  added_mid_cycle?: boolean;
  area: string;
  assignees: number[];
  body_md: string;
  branch_name: string;
  carry_count?: number;
  closed_at: string | null;
  created_at: string;
  cycle_key?: string | null;
  dependencies?: TicketDependencies | null;
  depends_on?: string[];
  doc_links?: DocLink[];
  due_date: string | null;
  id: number;
  key: string;
  labels: string[];
  phase?: PhaseRef | null;
  pr?: PrSummary | null;
  priority: string;
  readiness?: TicketReadiness;
  reporter_id: number;
  status: string;
  title: string;
  type: string;
  tz_items?: TicketTzItem[];
  tz_refs?: string[];
  updated_at: string;
  wip_warnings?: WipWarning[];
};
export type TzStatusCounts = {
  DONE: number;
  DROPPED: number;
  IN_PROGRESS: number;
  NOT_STARTED: number;
};
export type TzCounts = {
  by_status: TzStatusCounts;
  done_pct: number;
  dropped: number;
  linked: number;
  linked_pct: number;
  total: number;
};
export type TzSectionRow = {
  by_status: TzStatusCounts;
  code: string;
  done_pct: number;
  dropped: number;
  item_count: number;
  linked: number;
  linked_pct: number;
  optional_count: number;
  title: string;
  total: number;
};
export type TzUncoveredRow = {
  code: string;
  optional: boolean;
  section: string;
  status: string;
  text: string;
};
export type TzOverview = {
  differs_count: number;
  overall: TzCounts;
  scope: string;
  sections: TzSectionRow[];
  uncovered: TzUncoveredRow[];
};
export type TzImportItemRow = {
  action: "create" | "unchanged" | "differs";
  code: string;
  fields: string[];
};
export type TzImportItemCounts = {
  create: number;
  differs: number;
  unchanged: number;
};
export type TzImportLinkSkip = {
  code: string;
  ticket_key: string;
};
export type TzImportLinkCounts = {
  add: number;
  already: number;
  skipped_removed: number;
};
export type TzImportReport = {
  applied: boolean;
  item_rows: TzImportItemRow[];
  items: TzImportItemCounts;
  link_skips: TzImportLinkSkip[];
  links: TzImportLinkCounts;
  tickets_touched: number;
  warnings: string[];
};
export type TzImportRequest = {
  apply?: boolean;
  document: object;
};
export type TzTicketRef = {
  id: number;
  key: string;
  status: string;
  title: string;
};
export type TzItemRow = {
  code: string;
  optional: boolean;
  required: boolean;
  section: string;
  section_title: string;
  spec_line: number | null;
  status: string;
  status_set_at: string | null;
  suggested_status: string;
  suggestion_differs: boolean;
  text: string;
  tickets: TzTicketRef[];
};
export type TzItemList = {
  items: TzItemRow[];
};
export type TzItemPatch = {
  status: "NOT_STARTED" | "IN_PROGRESS" | "DONE" | "DROPPED";
};
export type InviteResult = {
  reason?: string | null;
  status: "invited" | "already_member" | "failed";
};
export type TemporaryPasswordResponse = {
  invite?: InviteResult | null;
  temporary_password: string;
  user: UserResponse;
};
export type UserCreateRequest = {
  email?: string | null;
  github_login?: string | null;
  name: string;
  role?: "lead" | "member";
  send_invite?: boolean;
  telegram_handle?: string | null;
  username: string;
};
export type UserPatchResponse = {
  avatar_color?: string | null;
  can_assign?: boolean;
  email?: string | null;
  email_verified?: boolean | null;
  github_linked?: boolean;
  github_login?: string | null;
  id: number;
  invite?: InviteResult | null;
  is_active: boolean;
  meeting_prefs?: MeetingPrefs | null;
  must_change_password: boolean;
  name: string;
  role: string;
  self_registered_at?: string | null;
  telegram_handle?: string | null;
  telegram_linked?: boolean;
  timezone: string;
  timezone_is_default: boolean;
  username: string;
};
export type UserPatchRequest = {
  avatar_color?: string | null;
  can_assign?: boolean;
  current_password?: string | null;
  email?: string | null;
  github_login?: string | null;
  name?: string | null;
  send_invite?: boolean;
  telegram_handle?: string | null;
  timezone?: string | null;
  username?: string | null;
};
export type LoginLinkResponse = {
  expires_at: string;
  url: string;
};
export type RoleChangeRequest = {
  role: "lead" | "member";
};
export type PersonWipOut = {
  count: number;
  limit: number;
  over: boolean;
  user_id: number;
};
export type WipResponse = {
  limits: WipLimits;
  people: PersonWipOut[];
  review: ReviewWipOut;
};
export const {
  useChangePasswordMutation,
  useRequestEmailLinkMutation,
  useSignInWithCodeMutation,
  useConsumeEmailLinkMutation,
  useLoginMutation,
  useLogoutMutation,
  useMeQuery,
  useLazyMeQuery,
  useGetAuthOptionsQuery,
  useLazyGetAuthOptionsQuery,
  useRefreshMutation,
  useRegisterMutation,
  useVerifyEmailMutation,
  useResendVerificationMutation,
  useDeleteCalendarFeedMutation,
  useGetCalendarFeedQuery,
  useLazyGetCalendarFeedQuery,
  useCreateCalendarFeedMutation,
  useListCyclesQuery,
  useLazyListCyclesQuery,
  useGetCycleQuery,
  useLazyGetCycleQuery,
  useCloseCycleMutation,
  useCycleHistoryQuery,
  useLazyCycleHistoryQuery,
  usePlanCycleMutation,
  useCycleUnassignedQuery,
  useLazyCycleUnassignedQuery,
  useGetDailyDayQuery,
  useLazyGetDailyDayQuery,
  useGetDailyHistoryQuery,
  useLazyGetDailyHistoryQuery,
  useGetMyDailyQuery,
  useLazyGetMyDailyQuery,
  usePutMyDailyMutation,
  useDeleteDocCommentMutation,
  useEditDocCommentMutation,
  useCreateDocPageMutation,
  useGetDocPageQuery,
  useLazyGetDocPageQuery,
  useSaveDocPageMutation,
  useArchiveDocPageMutation,
  useListDocCommentsQuery,
  useLazyListDocCommentsQuery,
  useAddDocCommentMutation,
  useListDocBacklinksQuery,
  useLazyListDocBacklinksQuery,
  useUnarchiveDocPageMutation,
  useListDocVersionsQuery,
  useLazyListDocVersionsQuery,
  useGetDocVersionQuery,
  useLazyGetDocVersionQuery,
  useSearchDocsQuery,
  useLazySearchDocsQuery,
  useListDocTreeQuery,
  useLazyListDocTreeQuery,
  useListGithubDeliveriesQuery,
  useLazyListGithubDeliveriesQuery,
  useResyncGithubMutation,
  useResyncDbSchemaMutation,
  useGetGithubStatusQuery,
  useLazyGetGithubStatusQuery,
  useListUnmappedAccountsQuery,
  useLazyListUnmappedAccountsQuery,
  useDismissUnmappedAccountMutation,
  useMapUnmappedAccountMutation,
  useAvailableTicketsQuery,
  useLazyAvailableTicketsQuery,
  useNextTicketsQuery,
  useLazyNextTicketsQuery,
  useGetMyWorkQuery,
  useLazyGetMyWorkQuery,
  useListMeetingsQuery,
  useLazyListMeetingsQuery,
  useCreateMeetingMutation,
  useGetMeetingPrefsQuery,
  useLazyGetMeetingPrefsQuery,
  usePutMeetingPrefsMutation,
  useGetMeetingQuery,
  useLazyGetMeetingQuery,
  useUpdateMeetingMutation,
  useCancelMeetingMutation,
  useGetMeetingOccurrenceQuery,
  useLazyGetMeetingOccurrenceQuery,
  useDeleteMeetingExceptionMutation,
  usePutMeetingExceptionMutation,
  useCreateMeetingNotesMutation,
  useDeleteMeetingRsvpMutation,
  usePutMeetingRsvpMutation,
  useListTimezonesQuery,
  useLazyListTimezonesQuery,
  useListPhasesQuery,
  useLazyListPhasesQuery,
  useCreatePhaseMutation,
  useDeletePhaseMutation,
  useGetPhaseQuery,
  useLazyGetPhaseQuery,
  useUpdatePhaseMutation,
  useGetPhaseGraphQuery,
  useLazyGetPhaseGraphQuery,
  useGetMyReportQuery,
  useLazyGetMyReportQuery,
  useGetTeamReportQuery,
  useLazyGetTeamReportQuery,
  useCreateMissingDraftsMutation,
  usePostTeamReportTelegramMutation,
  useSaveReportMutation,
  useRegenerateReportMutation,
  useSubmitReportMutation,
  useGetRoadmapQuery,
  useLazyGetRoadmapQuery,
  useImportRoadmapMutation,
  useSpecProgressQuery,
  useLazySpecProgressQuery,
  useListSystemJobsQuery,
  useLazyListSystemJobsQuery,
  useGetTeamSettingsQuery,
  useLazyGetTeamSettingsQuery,
  usePatchTeamSettingsMutation,
  useTeamStatusQuery,
  useLazyTeamStatusQuery,
  useDeleteTelegramLinkMutation,
  useCreateTelegramLinkMutation,
  useGetTelegramMeQuery,
  useLazyGetTelegramMeQuery,
  useSetTelegramNotifyMutation,
  useDeleteTeamChatMutation,
  useGetTeamChatQuery,
  useLazyGetTeamChatQuery,
  useCreateTeamChatTokenMutation,
  useGetTicketDevelopmentQuery,
  useLazyGetTicketDevelopmentQuery,
  useTakeTicketMutation,
  useGetTzOverviewQuery,
  useLazyGetTzOverviewQuery,
  useImportTzMutation,
  useListTzItemsQuery,
  useLazyListTzItemsQuery,
  useGetTzItemQuery,
  useLazyGetTzItemQuery,
  useUpdateTzItemMutation,
  useListUsersQuery,
  useLazyListUsersQuery,
  useCreateUserMutation,
  useDeactivateUserMutation,
  useGetUserQuery,
  useLazyGetUserQuery,
  usePatchUserMutation,
  useCreateLoginLinkMutation,
  useReactivateUserMutation,
  useResetPasswordMutation,
  useSetUserRoleMutation,
  useGetWipQuery,
  useLazyGetWipQuery,
} = injectedRtkApi;
