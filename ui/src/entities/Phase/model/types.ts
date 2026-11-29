// Entity names for the generated roadmap types (`npm run codegen` owns the shapes; never edit them
// by hand). The UI reads every phase field from these, so a schema change shows up as a type error.
export type {
  RoadmapResponse,
  RoadmapCounts,
  PhaseRow,
  PhaseDetail,
  PhaseLinkRef,
  PhaseProgress,
  PhaseTrack,
  RoadmapTrack,
  PhaseCreate,
  PhasePatch,
  ImportReport,
  ImportPhaseRow,
  ImportTicketRow,
  RoadmapImportRequest,
  PhaseGraph,
  PhaseGraphTicket,
  PhaseGraphOutside,
} from '@/shared/api'
