export { rtkApi, refreshAccessToken } from './rtkApi'
export type { LogoutReason, RefreshResult } from './tokenManager'
// Generated from api/openapi.json by `npm run codegen`; do not edit the generated file.
export * from './generated/trackerApi'
export { api, API_BASE_URL } from './apiConfig'
export {
  getErrorCode,
  getErrorExtra,
  getErrorKeys,
  errorMessage,
  hasErrorCopy,
  GENERIC_ERROR,
} from './getErrorCode'
export {
  attachmentId,
  attachmentPath,
  fetchAttachment,
  openAttachment,
  saveBlob,
  type AttachmentFile,
} from './attachmentFile'
export {
  setAccessToken,
  getAccessToken,
  clearAccessToken,
  isTokenExpiringSoon,
  getRefreshPromise,
} from './tokenManager'
export { getLinkSession, subscribeAccessToken, LINK_WINDOW_MS } from './tokenManager'
export type { LinkSession } from './tokenManager'
export { useLinkSession } from './useLinkSession'
