import { useRef, useState } from 'react'
import { App, Button, Dropdown, Grid, Modal, Tooltip, Typography } from 'antd'
import type { MenuProps } from 'antd'
import {
  CheckCircleOutlined,
  GithubOutlined,
  GlobalOutlined,
  KeyOutlined,
  LinkOutlined,
  MailOutlined,
  MoreOutlined,
  StopOutlined,
  TeamOutlined,
  UserSwitchOutlined,
} from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import {
  buildLoginMessage,
  isLeadUser,
  useCreateLoginLinkMutation,
  useDeactivateUserMutation,
  useLazyMeQuery,
  usePatchUserMutation,
  useReactivateUserMutation,
  useResetPasswordMutation,
  useSetUserRoleMutation,
  type User,
} from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteRoot } from '@/shared/const/router'
import { OneTimeSecret } from '@/shared/ui/OneTimeSecret'
import { ContactDetailsModal } from './ContactDetailsModal'
import { GitHubHandleModal } from './GitHubHandleModal'
import { SignInLinkReveal, type SignInLink } from './SignInLinkReveal'
import { TimeZoneModal } from './TimeZoneModal'

const { Text } = Typography

const LAST_LEAD = 'The team needs at least one lead. Make someone else a lead first.'
const STAYS_SUB_LEAD = ' They stay a sub-lead, so they can still assign tickets to other people.'

// The sign-in link refusals read differently from the caller's own account_deactivated line.
const SIGNIN_LINK_ERRORS: Record<string, string> = {
  account_deactivated: 'This account is deactivated. Reactivate it first.',
}

interface Props {
  user: User
  me: User | null
  activeLeadCount: number
}

// The reset reveal. Component state only: never Redux, the RTK cache, the URL or storage.
interface Reveal {
  name: string
  username: string
  password: string
}

/**
 * The lead's controls for one Users row (UI-SPEC §2, §3): reset password (confirm → one-time
 * reveal), copy a one-time sign-in link (confirm → reveal, U22/U23: active teammates other than
 * the caller), make sub-lead / remove sub-lead (08 D-06: active members other than the caller),
 * make lead / member, deactivate, and reactivate. Every action is open menu → pick →
 * confirm, except Reactivate, GitHub handle, Email and Telegram and Time zone (their own modals,
 * U15/U24/U42: every active user, the lead included). The last active lead cannot be demoted or deactivated here; the
 * server's `last_lead` guard stays authoritative for races.
 */
export const UserAdminActions = ({ user, me, activeLeadCount }: Props) => {
  const { message, modal } = App.useApp()
  const navigate = useNavigate()
  const screens = Grid.useBreakpoint()
  const [resetPassword] = useResetPasswordMutation()
  const [setUserRole] = useSetUserRoleMutation()
  const [deactivateUser] = useDeactivateUserMutation()
  const [reactivateUser] = useReactivateUserMutation()
  const [fetchMe] = useLazyMeQuery()
  const [patchUser] = usePatchUserMutation()
  const [createLoginLink] = useCreateLoginLinkMutation()
  const [reveal, setReveal] = useState<Reveal | null>(null)
  const [revealOpen, setRevealOpen] = useState(false)
  const [handleOpen, setHandleOpen] = useState(false)
  const [contactOpen, setContactOpen] = useState(false)
  const [zoneOpen, setZoneOpen] = useState(false)
  const [signInLink, setSignInLink] = useState<SignInLink | null>(null)
  const [signInLinkOpen, setSignInLinkOpen] = useState(false)
  // AntD keeps Esc and Not now live while the confirm's OK loads, so the menu could start a second
  // request that supersedes the first link. One request at a time.
  const creatingLinkRef = useRef(false)
  const [creatingLink, setCreatingLink] = useState(false)
  // Reactivate has no confirm, so nothing else shows that it is running or stops a second click.
  // The ref guards synchronously (state only updates after a render); the state drives the UI.
  const reactivatingRef = useRef(false)
  const [reactivating, setReactivating] = useState(false)

  const isSelf = me?.id === user.id
  const isLead = isLeadUser(user)
  const isLastLead = user.is_active && isLead && activeLeadCount === 1
  const { name } = user

  const showError = (e: unknown, overrides?: Record<string, string>) => {
    const code = getErrorCode(e)
    const override = code !== undefined && overrides ? overrides[code] : undefined
    message.error(override ?? errorMessage(code))
  }

  // onOk always resolves: the confirm closes, and a failure shows the mapped toast instead.
  const run =
    (action: () => Promise<unknown>, overrides?: Record<string, string>) => async () => {
      try {
        await action()
      } catch (e: unknown) {
        showError(e, overrides)
      }
    }

  const confirmReset = () =>
    modal.confirm({
      title: `Reset password for ${name}?`,
      content:
        "They'll be logged out everywhere, and their current password stops working. All their API tokens are revoked too, so their MCP clients stop working until they issue new tokens. You'll get a temporary password to send them.",
      okText: 'Reset password',
      onOk: run(async () => {
        const req = resetPassword({ userId: user.id })
        // Read the result once, then drop it from the mutation cache. Reset through the request's
        // own handle: the hook's `reset` captured here predates this request and would be a no-op.
        const res = await req.unwrap().finally(() => req.reset())
        setReveal({ name: res.user.name, username: res.user.username, password: res.temporary_password })
        setRevealOpen(true)
      }),
    })

  const confirmSignInLink = () => {
    if (creatingLinkRef.current) return
    modal.confirm({
      title: `Create a sign-in link for ${name}?`,
      content: `Anyone who opens it signs in as ${name}, once, within 24 hours. An earlier link you made for them stops working.`,
      okText: 'Create link',
      cancelText: 'Not now',
      onOk: run(async () => {
        if (creatingLinkRef.current) return
        creatingLinkRef.current = true
        setCreatingLink(true)
        try {
          const req = createLoginLink({ userId: user.id })
          // Read the URL once, then drop it from the mutation cache (the reset reveal's pattern).
          const res = await req.unwrap().finally(() => req.reset())
          setSignInLink({ name, url: res.url })
          setSignInLinkOpen(true)
        } finally {
          creatingLinkRef.current = false
          setCreatingLink(false)
        }
      }, SIGNIN_LINK_ERRORS),
    })
  }

  const confirmRole = () => {
    const role = isLead ? 'member' : 'lead'
    const selfDemotion = isSelf && role === 'member'
    modal.confirm({
      ...(selfDemotion
        ? {
            title: 'Make yourself a member?',
            content:
              "You'll lose access to this page right away. Another lead will have to make you a lead again.",
            okText: 'Make me a member',
          }
        : role === 'lead'
          ? {
              title: `Make ${name} a lead?`,
              content: 'Leads can manage users, cycles and labels, and post the team report.',
              okText: 'Make lead',
            }
          : {
              title: `Make ${name} a member?`,
              // D-11: demotion keeps the sub-lead flag, so the lead hears it before the tag appears.
              content: `They'll lose access to user management, cycle planning, labels and posting the team report.${
                user.can_assign ? STAYS_SUB_LEAD : ''
              }`,
              okText: 'Make member',
            }),
      onOk: run(async () => {
        await setUserRole({ userId: user.id, roleChangeRequest: { role } }).unwrap()
        if (selfDemotion) {
          // The auth slice picks up the refetched /auth/me, so the nav and guards follow.
          await fetchMe().unwrap().catch(() => undefined)
          message.success(`${name} is now a member`)
          navigate(getRouteRoot(), { replace: true })
          return
        }
        message.success(role === 'lead' ? `${name} is now a lead` : `${name} is now a member`)
      }),
    })
  }

  // D-06: the lead's one control for the flag. The PATCH carries only `can_assign`; the list
  // refetches through the Users tag invalidation, so there is no optimistic update.
  const confirmSubLead = () => {
    const on = !user.can_assign
    modal.confirm({
      ...(on
        ? {
            title: `Make ${name} a sub-lead?`,
            content:
              "Sub-leads can assign tickets to anyone, like a lead. They can't manage users, cycles, the roadmap, the ТЗ or meetings.",
            okText: 'Make sub-lead',
          }
        : {
            title: `Remove ${name} as a sub-lead?`,
            content:
              "They'll only be able to assign or unassign themselves. Tickets already assigned stay as they are.",
            okText: 'Remove sub-lead',
          }),
      onOk: run(async () => {
        await patchUser({ userId: user.id, userPatchRequest: { can_assign: !user.can_assign } }).unwrap()
        message.success(on ? `${name} is now a sub-lead.` : `${name} is no longer a sub-lead.`)
      }),
    })
  }

  const confirmDeactivate = () =>
    modal.confirm({
      title: `Deactivate ${name}?`,
      content:
        "They'll be logged out everywhere, and their API tokens and MCP access stop working. Their tickets, comments and history stay. You can reactivate them later.",
      okText: 'Deactivate',
      okButtonProps: { danger: true },
      onOk: run(async () => {
        await deactivateUser({ userId: user.id }).unwrap()
        message.success(`${name} is deactivated`)
      }),
    })

  // Restorative, so no confirm (UI-SPEC D7).
  const reactivate = async () => {
    if (reactivatingRef.current) return
    reactivatingRef.current = true
    setReactivating(true)
    try {
      await run(async () => {
        await reactivateUser({ userId: user.id }).unwrap()
        message.success(`${name} is active again. They can log in with their existing password.`)
      })()
    } finally {
      reactivatingRef.current = false
      setReactivating(false)
    }
  }

  const guarded = (label: string) =>
    isLastLead ? (
      <Tooltip title={LAST_LEAD}>
        <span>{label}</span>
      </Tooltip>
    ) : (
      label
    )

  const roleItem = {
    key: 'role',
    icon: <UserSwitchOutlined />,
    label: guarded(isLead ? 'Make member' : 'Make lead'),
    disabled: isLead && isLastLead,
  }

  // Only for active members other than you (UI-SPEC §3); never on a lead row or a deactivated one.
  const subLeadItem = {
    key: 'sub-lead',
    icon: <TeamOutlined />,
    label: user.can_assign ? 'Remove sub-lead' : 'Make sub-lead',
  }

  const githubItem = { key: 'github', icon: <GithubOutlined />, label: 'GitHub handle' }
  // U24: every active user, the lead included.
  const contactItem = { key: 'contact', icon: <MailOutlined />, label: 'Email and Telegram' }
  // U42: its own modal, right after Email and Telegram, for every active user, the lead included.
  const zoneItem = { key: 'timezone', icon: <GlobalOutlined />, label: 'Time zone' }

  let items: MenuProps['items']
  if (!user.is_active) {
    items = [
      {
        key: 'reactivate',
        icon: <CheckCircleOutlined />,
        label: 'Reactivate',
        disabled: reactivating,
      },
    ]
  } else if (isSelf) {
    // Your own password lives in Settings; the server refuses self-deactivation.
    items = isLead
      ? [githubItem, contactItem, zoneItem, roleItem]
      : [githubItem, contactItem, zoneItem]
  } else {
    items = [
      githubItem,
      contactItem,
      zoneItem,
      {
        key: 'signin-link',
        icon: <LinkOutlined />,
        label: 'Copy sign-in link',
        disabled: creatingLink,
      },
      { key: 'reset', icon: <KeyOutlined />, label: 'Reset password' },
      ...(isLead ? [] : [subLeadItem]),
      roleItem,
      { type: 'divider' },
      {
        key: 'deactivate',
        icon: <StopOutlined />,
        label: guarded('Deactivate'),
        danger: true,
        disabled: isLastLead,
      },
    ]
  }

  if (items.length === 0) return null

  const onMenuClick: MenuProps['onClick'] = ({ key }) => {
    if (key === 'github') setHandleOpen(true)
    else if (key === 'contact') setContactOpen(true)
    else if (key === 'timezone') setZoneOpen(true)
    else if (key === 'signin-link') confirmSignInLink()
    else if (key === 'reset') confirmReset()
    else if (key === 'sub-lead') confirmSubLead()
    else if (key === 'role') confirmRole()
    else if (key === 'deactivate') confirmDeactivate()
    else if (key === 'reactivate') void reactivate()
  }

  return (
    <>
      <Dropdown trigger={['click']} menu={{ items, onClick: onMenuClick }}>
        <Button
          size={screens.md ? 'small' : undefined}
          icon={<MoreOutlined />}
          aria-label={`Actions for ${name}`}
          loading={reactivating}
        />
      </Dropdown>
      {user.is_active && (
        <>
          <GitHubHandleModal user={user} open={handleOpen} onClose={() => setHandleOpen(false)} />
          <ContactDetailsModal
            user={user}
            isSelf={isSelf}
            open={contactOpen}
            onClose={() => setContactOpen(false)}
          />
          <TimeZoneModal user={user} open={zoneOpen} onClose={() => setZoneOpen(false)} />
        </>
      )}
      <SignInLinkReveal
        open={signInLinkOpen}
        link={signInLink}
        onDone={() => setSignInLinkOpen(false)}
        afterClose={() => setSignInLink(null)}
      />
      <Modal
        open={revealOpen}
        title={reveal ? `Password reset for ${reveal.name}` : undefined}
        closable={false}
        maskClosable={false}
        keyboard={false}
        destroyOnHidden
        afterClose={() => setReveal(null)}
        footer={
          <Button type="primary" onClick={() => setRevealOpen(false)}>
            I've saved the password
          </Button>
        }
      >
        {reveal && (
          <OneTimeSecret
            value={reveal.password}
            label="Temporary password"
            warningTitle="Copy this password now. It's shown only once."
            warningBody={`${reveal.name} has been logged out everywhere, and their API tokens are revoked, so their MCP clients stop working too. They must change this password at their next login, then issue new API tokens in Settings.`}
            details={
              <Text>
                Username: <Text code>{reveal.username}</Text>
              </Text>
            }
            extraCopy={{
              label: 'Copy login message',
              text: buildLoginMessage(reveal.username, reveal.password),
              copiedMessage: 'Login message copied',
            }}
          />
        )}
      </Modal>
    </>
  )
}
