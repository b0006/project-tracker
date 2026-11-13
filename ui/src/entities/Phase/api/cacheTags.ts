import { trackerApi } from '@/shared/api'

// The generated roadmap endpoints all use their OpenAPI tag ('roadmap'). Every roadmap query's
// tags are overridden here, so nothing provides 'roadmap' and no write invalidates it; a new
// roadmap query must get its own entry below. Kept here, not in the generated file, which codegen
// overwrites:
// - the overview (`Roadmap`) is one payload: counts, open, recently closed and the backlog;
// - the phase lists (`PhaseList`) back Show all done phases and the ticket Phase field options;
// - one phase caches per number (`Phase`, id = the number it was asked with);
// - the dependency graph caches under the same `Phase` id, plus `TicketDeps`, so any ticket or
//   link write (status, phase, a need added or removed) refetches it, as does any phase write;
// - a create changes the overview and the lists, and every `Phase`: the phases it depends on gain
//   a Blocks line, and a 404 cached for its number must refetch;
// - an update or a delete can renumber or drop a phase, and dependency lines on other phases name
//   it, so every `Phase` goes; a renumber also changes the phase shown on that phase's tickets, so
//   the ticket tags go too;
// - an applied import creates phases, dependencies and tickets (TODO and BACKLOG, no cycle), so it
//   also refreshes the ticket lists, My work, the cycles and the team views. A preview writes
//   nothing and invalidates nothing, and neither does a failed apply (the import is one
//   transaction). A failed create, update or delete still refetches: `phase_num_taken`,
//   `stale_phase` and `phase_has_tickets` all mean the server moved on, and the refetch shows it.
const PHASE_TAGS = ['Roadmap', 'PhaseList', 'Phase'] as const
const TICKET_TAGS = ['Ticket', { type: 'TicketList', id: 'LIST' }] as const

trackerApi.enhanceEndpoints({
  endpoints: {
    getRoadmap: {
      providesTags: ['Roadmap'],
    },
    listPhases: {
      providesTags: ['PhaseList'],
    },
    getPhase: {
      providesTags: (_r, _e, { num }) => [{ type: 'Phase', id: num }],
    },
    getPhaseGraph: {
      providesTags: (_r, _e, { num }) => [{ type: 'Phase', id: num }, 'TicketDeps'],
    },
    createPhase: {
      invalidatesTags: [...PHASE_TAGS],
    },
    updatePhase: {
      invalidatesTags: [...PHASE_TAGS, ...TICKET_TAGS],
      // The PATCH answer is the updated phase (`PhaseDetail`, tickets included). It goes into the
      // cached `getPhase` entry at once, so every reader (the status Select, Edit phase) has the
      // new revision before the invalidation refetch lands; reading the old one there would be
      // refused as a false `stale_phase` (05.2 ui R2 WR-03). It patches the entry in place and
      // leaves its request alone, so the refetch still replaces it with the server's latest. Only
      // a newer revision is written, and a renumber is skipped: the old number's entry refetches
      // into a 404 and the editor moves the URL to the new one.
      async onQueryStarted({ num }, { dispatch, queryFulfilled }) {
        // A failed PATCH writes nothing: the invalidation refetch shows the server's state.
        const result = await queryFulfilled.catch(() => null)
        if (result === null || result.data.num !== num) return
        const { data } = result
        dispatch(
          trackerApi.util.updateQueryData('getPhase', { num }, (draft) =>
            data.revision > draft.revision ? data : undefined,
          ),
        )
      },
    },
    deletePhase: {
      invalidatesTags: [...PHASE_TAGS, ...TICKET_TAGS],
    },
    importRoadmap: {
      invalidatesTags: (result, _e, { roadmapImportRequest }) =>
        result && roadmapImportRequest.apply === true
          ? [...PHASE_TAGS, ...TICKET_TAGS, { type: 'Dashboard', id: 'ME' }, 'cycles', 'team']
          : [],
    },
  },
})
