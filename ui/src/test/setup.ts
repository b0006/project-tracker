import '@testing-library/jest-dom/vitest'

// AntD uses matchMedia; jsdom doesn't.
if (typeof window !== 'undefined' && !window.matchMedia) {
  // @ts-expect-error jsdom polyfill
  window.matchMedia = () => ({
    matches: false,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
    onchange: null,
    media: '',
  })
}

// jsdom has no scrollIntoView. AntD Mentions (@rc-component/mentions DropdownMenu) calls it on the
// active option in an effect, so a test that opens the @ list could throw an unhandled error after
// it finished, depending on timing (CI flake on 97401d1). A no-op is enough for jsdom.
if (typeof Element !== 'undefined' && !Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = function scrollIntoView() {}
}
