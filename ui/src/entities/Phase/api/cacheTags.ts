import { trackerApi } from '@/shared/api'

// The generated roadmap endpoints all use their OpenAPI tag ('roadmap'). Every roadmap query's
// tags are overridden here, so nothing provides 'roadmap' and no write invalidates it; a new
// roadmap query must get its own entry below. Kept here, not in the generated file, which codegen
// overwrites:
// - the overview (`Roadmap`) is one payload: counts, open, recently closed and the backlog;
// - the phase lists (`PhaseList`) back Show all done phases and the ticket Phase field options;
// - one phase caches per number (`Phase`, id = the number it was asked with);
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
    createPhase: {
      invalidatesTags: [...PHASE_TAGS],
    },
    updatePhase: {
      invalidatesTags: [...PHASE_TAGS, ...TICKET_TAGS],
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
