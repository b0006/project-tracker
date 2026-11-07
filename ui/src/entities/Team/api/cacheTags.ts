import { trackerApi } from '@/shared/api'

// The generated team queries (`teamStatus`, `specProgress`, `getMyWork`) already provide the
// OpenAPI tag 'team'. The writes that change what they show invalidate it where those mutations
// live: `takeTicket`, `planCycle` and `closeCycle` in `entities/Cycle/api/cacheTags.ts`, every
// ticket write in `entities/Ticket/api/ticketApi.ts`, every comment write in
// `entities/Comment/api/commentApi.ts`, and the report and notification writes.
// Kept here, not in the generated file, which codegen overwrites; the team endpoints themselves
// need no enhancement yet.
trackerApi.enhanceEndpoints({ endpoints: {} })
