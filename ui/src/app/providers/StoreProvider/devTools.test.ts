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

  it('redacts both calendar feed links from createCalendarFeed (Phase 7 R1 WR-02)', () => {
    const options = devToolsOptions(true)
    if (!options) throw new Error('expected DevTools options in development')
    const TOKEN = 'ulcal_s3cReTfEeDtOkEn'
    const action = {
      type: 'api/executeMutation/fulfilled',
      payload: {
        url: `https://ulbi.soadap.com/api/v1/calendar/${TOKEN}.ics`,
        webcal_url: `webcal://ulbi.soadap.com/api/v1/calendar/${TOKEN}.ics`,
        created_at: '2026-11-10T08:00:00Z',
      },
      meta: { arg: { endpointName: 'createCalendarFeed', originalArgs: undefined } },
    }
    const dump = JSON.stringify(options.actionSanitizer!(action, 0))
    expect(dump).not.toContain(TOKEN)
    expect(dump).not.toContain('webcal://')
    expect(dump).toContain('2026-11-10T08:00:00Z')
    const snapshot = JSON.stringify(options.stateSanitizer!({ api: { mutations: { r1: { data: action.payload } } } }, 0))
    expect(snapshot).not.toContain(TOKEN)
  })

  it('redacts the Telegram deep link, startgroup link and /bindchat command (review round 1 WR-05)', () => {
    const options = devToolsOptions(true)
    if (!options) throw new Error('expected DevTools options in development')
    const LINK = 'https://t.me/ulbi12_bot?start=k3Y9tOkEn'
    const GROUP = 'https://t.me/ulbi12_bot?startgroup=tEaMcHaT'
    const COMMAND = '/bindchat@ulbi12_bot tEaMcHaT'
    const link = {
      type: 'api/executeMutation/fulfilled',
      payload: { url: LINK, expires_at: '2026-11-08T12:30:00Z' },
      meta: { arg: { endpointName: 'createTelegramLink', originalArgs: undefined } },
    }
    const chat = {
      type: 'api/executeMutation/fulfilled',
      payload: { startgroup_url: GROUP, command: COMMAND, expires_at: '2026-11-08T12:30:00Z' },
      meta: { arg: { endpointName: 'createTeamChatToken', originalArgs: undefined } },
    }
    for (const action of [link, chat]) {
      const dump = JSON.stringify(options.actionSanitizer!(action, 0))
      for (const secret of ['k3Y9tOkEn', 'tEaMcHaT', 't.me/']) expect(dump).not.toContain(secret)
      expect(dump).toContain('2026-11-08T12:30:00Z')
    }
    // The snapshot taken before `req.reset()` drops the mutation result.
    const state = { api: { mutations: { r1: { data: chat.payload }, r2: { data: link.payload } } } }
    const snapshot = JSON.stringify(options.stateSanitizer!(state, 0))
    for (const secret of ['k3Y9tOkEn', 'tEaMcHaT', 't.me/']) expect(snapshot).not.toContain(secret)
  })

  it('leaves primitives and non-plain objects alone', () => {
    const err = new Error('x')
    expect(redactSecrets(err)).toBe(err)
    expect(redactSecrets('password')).toBe('password')
    expect(redactSecrets(null)).toBeNull()
  })
})
