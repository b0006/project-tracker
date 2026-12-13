import './api/cacheTags'

export type {
  RoadmapResponse,
  RoadmapCounts,
  PhaseRow,
  PhaseDetail,
  PhaseLinkRef,
  // The component below owns the name PhaseProgress; the counts type is exported as this.
  PhaseProgress as PhaseProgressCounts,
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
} from './model/types'
// Roadmap endpoints are generated from the OpenAPI schema (tag `roadmap`); the rest of the UI
// reaches them only through this barrel. Run `npm run codegen` after changing a roadmap route.
export {
  useGetRoadmapQuery,
  useListPhasesQuery,
  useGetPhaseQuery,
  useGetPhaseGraphQuery,
  useCreatePhaseMutation,
  useUpdatePhaseMutation,
  useDeletePhaseMutation,
  useImportRoadmapMutation,
} from '@/shared/api'
export {
  PHASE_NUM_RE,
  isValidPhaseNum,
  numKey,
  comparePhaseNum,
  isBacklogNum,
  sortByNum,
} from './lib/phaseNum'
export { PHASE_STATUS_WORD, phaseStatusWord } from './lib/statusWord'
export { DAY_FORMS, OPEN_TICKET_FORMS } from './lib/countForms'
export { PhaseNum, PhaseStatusTag, OptionalTag, PhaseTitle } from './ui/PhaseParts'
export { PhaseReadiness, PhaseBlocks, PhaseDepLink } from './ui/PhaseReadiness'
export { PhaseProgress } from './ui/PhaseProgress'
export { PhaseTrackTag, PhaseDates } from './ui/PhaseTrack'
export {
  TRACK_WORD,
  trackWord,
  trackLine,
  formatPhaseDay,
  formatPhaseDates,
  type TrackState,
} from './lib/track'
