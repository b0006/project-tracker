export { ProfileContactFields } from './ProfileContactFields'
// The pure rules moved to entities/User (05.1-15) so the Users-page features can share them.
export { contactPatch, emailDiffers, CONTACT_FIELD_OF_CODE } from '@/entities/User'
export type { ContactValues } from '@/entities/User'
