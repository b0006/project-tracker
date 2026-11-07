import { trackerApi } from '@/shared/api'

// The generated team queries (`teamStatus`, `specProgress`, `getMyWork`) already provide the
// OpenAPI tag 'team'; the writes that change what they show (take, plan, close) invalidate it in
// `entities/Cycle/api/cacheTags.ts`. Kept here, not in the generated file, which codegen
// overwrites; nothing to enhance on the team endpoints themselves yet.
trackerApi.enhanceEndpoints({ endpoints: {} })
