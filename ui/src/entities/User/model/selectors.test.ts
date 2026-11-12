import { describe, expect, it } from 'vitest'
import type { User } from './types'
import { canAssignOthers, isSubLead, selectCanAssignOthers } from './selectors'

// The capability truth table (08 UI-SPEC §1): the one place the UI decides who may assign others.
const u = (over: Partial<User> = {}): User =>
  ({
    id: 2,
    username: 'boris',
    name: 'Boris',
    role: 'member',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    ...over,
  }) as User

type State = Parameters<typeof selectCanAssignOthers>[0]
const stateWith = (user: User | null) => ({ auth: { user } }) as unknown as State

describe('canAssignOthers', () => {
  it('an active lead may', () => expect(canAssignOthers(u({ role: 'lead' }))).toBe(true))
  it('a plain member may not', () => expect(canAssignOthers(u({ can_assign: false }))).toBe(false))
  it('a member with the flag may', () => expect(canAssignOthers(u({ can_assign: true }))).toBe(true))
  it('a deactivated member with the flag may not', () =>
    expect(canAssignOthers(u({ can_assign: true, is_active: false }))).toBe(false))
  it('a deactivated lead may not', () =>
    expect(canAssignOthers(u({ role: 'lead', is_active: false }))).toBe(false))
  it('a missing can_assign counts as false', () => {
    const legacy = u()
    delete (legacy as Partial<User>).can_assign
    expect(canAssignOthers(legacy)).toBe(false)
  })
})

describe('isSubLead', () => {
  it('a member with the flag is a sub-lead', () => expect(isSubLead(u({ can_assign: true }))).toBe(true))
  it('a lead with the flag is just a lead', () =>
    expect(isSubLead(u({ role: 'lead', can_assign: true }))).toBe(false))
  it('a deactivated member with the flag still reads sub-lead', () =>
    expect(isSubLead(u({ can_assign: true, is_active: false }))).toBe(true))
  it('a member without the flag is not', () => expect(isSubLead(u())).toBe(false))
})

describe('selectCanAssignOthers', () => {
  it('is false with no signed-in user', () => expect(selectCanAssignOthers(stateWith(null))).toBe(false))
  it('is true for a signed-in sub-lead', () =>
    expect(selectCanAssignOthers(stateWith(u({ can_assign: true })))).toBe(true))
  it('is false for a signed-in plain member', () =>
    expect(selectCanAssignOthers(stateWith(u()))).toBe(false))
  it('is true for a signed-in lead', () =>
    expect(selectCanAssignOthers(stateWith(u({ role: 'lead' })))).toBe(true))
})
