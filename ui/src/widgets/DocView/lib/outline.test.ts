import { afterEach, describe, expect, it } from 'vitest'
import { jumpToHeading } from './outline'

afterEach(() => {
  document.body.innerHTML = ''
})

describe('jumpToHeading (IN-07)', () => {
  it('finds a body heading whose anchor equals an app id outside the page view', () => {
    document.body.innerHTML =
      '<div id="root"><div data-doc-body=""><h2 id="root" tabindex="-1">Root</h2></div></div>'
    const heading = document.querySelector('h2') as HTMLElement
    expect(jumpToHeading('root')).toBe(true)
    expect(document.activeElement).toBe(heading)
  })

  it('stays inside the given scope', () => {
    document.body.innerHTML =
      '<h2 id="intro" tabindex="-1">Outside</h2><section><h2 id="other">Other</h2></section>'
    expect(jumpToHeading('intro', document.querySelector('section') as HTMLElement)).toBe(false)
  })

  it('compares ids as text, never as a selector', () => {
    document.body.innerHTML = '<div data-doc-body=""><h2 id="a&quot;]" tabindex="-1">Q</h2></div>'
    expect(jumpToHeading('a"]')).toBe(true)
  })
})
