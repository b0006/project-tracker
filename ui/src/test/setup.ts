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
