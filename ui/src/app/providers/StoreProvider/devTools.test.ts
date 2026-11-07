import { describe, expect, it } from 'vitest'
import { REDACTED, devToolsOptions, redactSecrets } from './devTools'

describe('Redux DevTools (WR-UI-05)', () => {
  it('is off in production builds', () => {
    expect(devToolsOptions(false)).toBe(false)
  })

  it('in development, redacts every secret from RTK Query actions and state', () => {
    const options = devToolsOptions(true)
    if (!options) throw new Error('expected DevTools options in development')
    const action = {
      type: 'api/executeMutation/fulfilled',
      payload: { access_token: 'AT', user: { username: 'andrey' }, temporary_password: 'TP' },
      meta: {
        arg: {
          originalArgs: {
            loginRequest: { username: 'andrey', password: 'PW' },
            changePasswordRequest: { current_password: 'CUR', new_password: 'NEW' },
          },
        },
      },
    }
    const clean = options.actionSanitizer!(action, 0)
    const dump = JSON.stringify(clean)
    for (const secret of ['"AT"', '"TP"', '"PW"', '"CUR"', '"NEW"']) expect(dump).not.toContain(secret)
    expect(dump).toContain('andrey')
    expect(clean.payload.access_token).toBe(REDACTED)
    // The original is untouched: the sanitizer copies, it never mutates the store's objects.
    expect(action.payload.access_token).toBe('AT')

    const state = { api: { mutations: { r1: { data: [{ token: 'skut_raw' }] } } } }
    expect(JSON.stringify(options.stateSanitizer!(state, 0))).not.toContain('skut_raw')
  })

  it('leaves primitives and non-plain objects alone', () => {
    const err = new Error('x')
    expect(redactSecrets(err)).toBe(err)
    expect(redactSecrets('password')).toBe('password')
    expect(redactSecrets(null)).toBeNull()
  })
})
