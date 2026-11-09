// Entity names for the generated team read-model types (`npm run codegen` owns the shapes; never
// edit them by hand). The Team page and My work read every field from these, so a schema change
// shows up as a type error.
export type {
  TeamStatusResponse as TeamStatus,
  TeamPerson,
  TeamDaily,
  PersonDaily,
  TeamTicket,
  TeamAssignee,
  StuckTicket,
  DailyBlockerRef,
  CycleProgress,
  SpecProgressRow,
  MyWorkResponse as MyWork,
  MyWorkGroup,
  MentionRow,
} from '@/shared/api'
