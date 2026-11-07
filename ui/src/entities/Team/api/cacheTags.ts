import { trackerApi } from '@/shared/api'

// The generated team queries (`teamStatus`, `specProgress`, `getMyWork`) already provide the
// OpenAPI tag 'team'. The writes that change what they show invalidate it where those mutations
// are enhanced: `takeTicket`, `planCycle` and `closeCycle` in `entities/Cycle/api/cacheTags.ts`.
// Kept here, not in the generated file, which codegen overwrites; the team endpoints themselves
// need no enhancement yet.
trackerApi.enhanceEndpoints({ endpoints: {} })
