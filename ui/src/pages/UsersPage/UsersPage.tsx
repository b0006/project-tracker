import { useEffect, useMemo, useRef, useState } from 'react'
import { Alert, App, Button, Flex, Grid, Space, Table, Tag, Tooltip, Typography, theme } from 'antd'
import { CopyOutlined, PlusOutlined, SendOutlined } from '@ant-design/icons'
import type { TableColumnsType } from 'antd'
import { useSelector } from 'react-redux'
import { useSearchParams } from 'react-router-dom'
import {
  RoleTag,
  isLeadUser,
  isSubLead,
  isValidTelegram,
  selectUser,
  useListUsersQuery,
  type User,
} from '@/entities/User'
import { githubProfileUrl } from '@/entities/GitHub'
import { UserForm } from '@/features/UserForm'
import { UserAdminActions } from '@/features/UserAdminActions'
import { UnmappedAccountsPanel } from '@/widgets/UnmappedAccountsPanel'
import { UserAvatar } from '@/shared/ui/UserAvatar'
import { getRouteRegister } from '@/shared/const/router'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'

const { Title, Text, Link } = Typography

const NOT_SEEN_YET =
  "GitHub hasn't sent any activity from this handle yet. The account is matched by GitHub's numeric id the first time it shows up, so check the spelling if this stays."
const UNCONFIRMED_TIP = 'Not confirmed yet. Signing in with an email link sent to it confirms it.'
const LINKED_TIP = "Gets Telegram messages from the tracker's bot."
const SUB_LEAD_TIP = 'A member who can assign tickets to anyone. Only a lead can change this.'
const SYSTEM_FOOTNOTE =
  "Work from GitHub accounts that aren't mapped to anyone is credited to the built-in GitHub account. It can't log in and isn't listed here."
const ONBOARDING_HINT =
  'Send your team the registration link. Anyone in the ulbi-project-group-12 GitHub organization can register there and joins as a member. You can also create accounts for them.'
const COPY_REGISTRATION_LINK = 'Copy registration link'

// formatTimestamp drops the date on the same local day ("16:20"), which would read
// "Registered themselves on 16:20". An epoch `now` never shares a day, so the date always shows.
const ALWAYS_WITH_DATE = new Date(0)

// The bell's member_joined link (D-21, D-32) and typed URLs: only an all-digits id selects a row
// (T-05.1-71). It is compared with loaded row ids and never rendered or sent anywhere.
const parseUserParam = (raw: string | null): number | null =>
  raw !== null && /^\d+$/.test(raw) ? Number(raw) : null

// Active first, then deactivated; alphabetical by display name inside each group (UI-SPEC §2).
const byActiveThenName = (a: User, b: User) =>
  Number(b.is_active) - Number(a.is_active) || a.name.localeCompare(b.name)

/**
 * Users (lead only, behind RequireLead). About nine people, so no pagination. With only the
 * lead in the list, an onboarding hint points at Create account.
 */
export const UsersPage = () => {
  const me = useSelector(selectUser)
  const { token } = theme.useToken()
  const { message } = App.useApp()
  const screens = Grid.useBreakpoint()
  const { data, isFetching, isError, refetch } = useListUsersQuery()
  const [createOpen, setCreateOpen] = useState(false)
  const [searchParams] = useSearchParams()
  const selectedId = parseUserParam(searchParams.get('user'))
  const tableWrapRef = useRef<HTMLDivElement>(null)
  const scrolledFor = useRef<number | null>(null)

  const users = useMemo(() => [...(data ?? [])].sort(byActiveThenName), [data])
  const activeCount = users.filter((u) => u.is_active).length
  const activeLeadCount = users.filter((u) => u.is_active && isLeadUser(u)).length
  const selectedLoaded = selectedId !== null && users.some((u) => u.id === selectedId)

  // U27: scroll the selected row into view once, after the first load that contains it. The ref
  // is keyed to the id, so a refetch does not scroll again but a new ?user= does.
  useEffect(() => {
    if (!selectedLoaded || selectedId === null || scrolledFor.current === selectedId) return
    const row = tableWrapRef.current?.querySelector<HTMLElement>(`tr[data-row-key="${selectedId}"]`)
    if (!row) return
    scrolledFor.current = selectedId
    row.scrollIntoView({ block: 'center' })
  }, [selectedLoaded, selectedId])

  // D-27, Interaction Contract 8: the fixed public registration link is not a secret. It is
  // built on the client and needs no request; the footnote keeps it selectable by hand.
  const registrationUrl = window.location.origin + getRouteRegister()
  const copyRegistrationLink = async () => {
    try {
      await navigator.clipboard.writeText(registrationUrl)
      message.success('Registration link copied')
    } catch {
      message.error("Couldn't copy. Select the link and copy it by hand.")
    }
  }

  const columns: TableColumnsType<User> = [
    {
      key: 'avatar',
      title: '',
      width: 56,
      render: (_, u) => <UserAvatar name={u.name} color={u.avatar_color} />,
    },
    {
      key: 'name',
      title: 'Name',
      ellipsis: { showTitle: true },
      render: (_, u) => (
        <>
          <span title={u.name}>
            <Text strong={u.is_active} type={u.is_active ? undefined : 'secondary'}>
              {u.name}
            </Text>
            {u.id === me?.id && (
              <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                {' (you)'}
              </Text>
            )}
          </span>
          {/* U26: accounts people created themselves at /group12 carry a second line (D-27). */}
          {u.self_registered_at && (
            <Text
              type="secondary"
              style={{ display: 'block', fontSize: token.fontSizeSM, marginTop: token.marginXXS }}
            >
              {`Registered themselves on ${formatTimestamp(u.self_registered_at, ALWAYS_WITH_DATE)}`}
            </Text>
          )}
        </>
      ),
    },
    {
      key: 'username',
      title: 'Username',
      dataIndex: 'username',
      ellipsis: { showTitle: true },
    },
    {
      // U25: one line with ellipsis and the full address as the title; a lead-set or not yet
      // confirmed address carries the `unconfirmed` tag (U28).
      key: 'email',
      title: 'Email',
      width: 240,
      render: (_, u) => {
        if (!u.email) return <Text type="secondary">—</Text>
        return (
          <Flex align="center" gap={token.marginXXS} style={{ minWidth: 0 }}>
            <Text ellipsis title={u.email} style={{ minWidth: 0 }}>
              {u.email}
            </Text>
            {!u.email_verified && (
              <Tooltip title={UNCONFIRMED_TIP}>
                <Tag color="warning" style={{ marginInlineEnd: 0, flexShrink: 0 }}>
                  unconfirmed
                </Tag>
              </Tooltip>
            )}
          </Flex>
        )
      },
    },
    {
      // U25: a t.me link only for a handle passing the client rule (T-05.1-54); otherwise text.
      // Phase 6 T21: a user the bot can reach (`telegram_linked`, never the chat id) gets the
      // neutral `linked` tag after the handle, or alone without one. The handle keeps its
      // ellipsis; the tag never ellipsizes and wraps to the next line in the 190 px column.
      key: 'telegram',
      title: 'Telegram',
      width: 190,
      ellipsis: { showTitle: true },
      render: (_, u) => {
        const tag = u.telegram_linked ? (
          <Tooltip title={LINKED_TIP}>
            <Tag icon={<SendOutlined />} style={{ marginInlineEnd: 0, flexShrink: 0 }}>
              linked
            </Tag>
          </Tooltip>
        ) : null
        if (!u.telegram_handle) return tag ?? <Text type="secondary">—</Text>
        const handle = `@${u.telegram_handle}`
        const linkable = isValidTelegram(u.telegram_handle)
        if (!tag) {
          return linkable ? (
            <Link
              href={`https://t.me/${u.telegram_handle}`}
              target="_blank"
              rel="noopener noreferrer"
              title={handle}
            >
              {handle}
            </Link>
          ) : (
            <Text title={handle}>{handle}</Text>
          )
        }
        return (
          <Space
            size={token.marginXXS}
            wrap
            style={{ maxWidth: '100%' }}
            styles={{ item: { maxWidth: '100%', minWidth: 0 } }}
          >
            {linkable ? (
              <Link
                href={`https://t.me/${u.telegram_handle}`}
                target="_blank"
                rel="noopener noreferrer"
                title={handle}
                ellipsis
                style={{ maxWidth: '100%' }}
              >
                {handle}
              </Link>
            ) : (
              <Text title={handle} ellipsis style={{ maxWidth: '100%' }}>
                {handle}
              </Text>
            )}
            {tag}
          </Space>
        )
      },
    },
    {
      // U18: the handle links to the profile only after GitHub's rule and the shared link guard
      // (T-04-44); "not seen yet" until the first delivery binds GitHub's numeric id (D-19).
      key: 'github',
      title: 'GitHub',
      width: 160,
      render: (_, u) => {
        if (!u.github_login) return <Text type="secondary">—</Text>
        const href = githubProfileUrl(u.github_login)
        const handle = `@${u.github_login}`
        return (
          <span>
            {href ? (
              <Link href={href} target="_blank" rel="noopener noreferrer">
                {handle}
              </Link>
            ) : (
              <Text>{handle}</Text>
            )}
            {!u.github_linked && (
              <Tooltip title={NOT_SEEN_YET}>
                <Text
                  type="secondary"
                  style={{ fontSize: token.fontSizeSM, marginInlineStart: token.marginXXS }}
                >
                  · not seen yet
                </Text>
              </Tooltip>
            )}
          </span>
        )
      },
    },
    {
      key: 'role',
      title: 'Role',
      width: 96,
      // One tag per row: lead / sub-lead / member. Only here does sub-lead explain itself (UI-SPEC §2);
      // the span takes the Tooltip's hover handlers, which RoleTag does not forward.
      render: (_, u) => {
        const tag = <RoleTag isLead={isLeadUser(u)} subLead={isSubLead(u)} />
        return isSubLead(u) ? (
          <Tooltip title={SUB_LEAD_TIP}>
            <span>{tag}</span>
          </Tooltip>
        ) : (
          tag
        )
      },
    },
    {
      key: 'status',
      title: 'Status',
      width: 200,
      render: (_, u) =>
        u.is_active ? (
          <Space size={4}>
            <Tag color="success">active</Tag>
            {u.must_change_password && (
              <Tooltip title="Hasn't set their own password yet. They'll be asked to on next login.">
                <Tag color="warning">temp password</Tag>
              </Tooltip>
            )}
          </Space>
        ) : (
          <Tag>deactivated</Tag>
        ),
    },
    {
      key: 'actions',
      title: '',
      width: 64,
      align: 'right',
      render: (_, u) => <UserAdminActions user={u} me={me} activeLeadCount={activeLeadCount} />,
    },
  ]

  return (
    <div>
      <Flex justify="space-between" align="center" gap={16} style={{ marginBottom: token.margin }}>
        <Title level={3} style={{ margin: 0 }}>
          Users
        </Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
          Create account
        </Button>
      </Flex>

      {/* Only a list that never loaded swaps the table for the error Alert. A failed refetch keeps
          the table mounted: a row's reset-password reveal lives inside it (WR-UI-03), and the
          one-time password would be lost with it. */}
      {isError && !data ? (
        <Alert
          type="error"
          showIcon
          title="Couldn't load users."
          description="Check your connection and try again."
          action={<Button onClick={() => void refetch()}>Retry</Button>}
        />
      ) : (
        <>
          {isError && (
            <Alert
              type="warning"
              showIcon
              title="Couldn't refresh users."
              description="Showing the last loaded list. Check your connection and try again."
              action={<Button onClick={() => void refetch()}>Retry</Button>}
              style={{ marginBottom: token.margin }}
            />
          )}
          {/* U20: GitHub accounts nobody is mapped to sit above the table, only when there are any. */}
          <UnmappedAccountsPanel />
          {activeCount === 1 && (
            <Alert
              type="info"
              showIcon
              title="You're the only one here"
              description={ONBOARDING_HINT}
              action={
                <Button size="small" icon={<CopyOutlined />} onClick={() => void copyRegistrationLink()}>
                  {COPY_REGISTRATION_LINK}
                </Button>
              }
              style={{ marginBottom: token.margin }}
            />
          )}
          <div ref={tableWrapRef}>
            <Table<User>
              rowKey="id"
              loading={isFetching}
              dataSource={users}
              columns={columns}
              pagination={false}
              scroll={{ x: 1340 }}
              // U27: the row the bell's "New member" notice points at keeps the accent tint while
              // ?user= is in the URL.
              onRow={(u) =>
                u.id === selectedId ? { style: { background: token.colorPrimaryBg } } : {}
              }
            />
          </div>
          {/* U19: the built-in GitHub account is explained, not listed. */}
          <Text
            type="secondary"
            style={{ display: 'block', fontSize: token.fontSizeSM, marginTop: token.marginXS }}
          >
            {SYSTEM_FOOTNOTE}
          </Text>
          {/* U18: the registration link, always. Below sm the URL wraps and the button gets its
              own line, so the page never scrolls sideways. */}
          <div
            data-testid="registration-footnote"
            style={{ fontSize: token.fontSizeSM, marginTop: token.marginXS }}
          >
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              Teammates in the ulbi-project-group-12 GitHub organization can register themselves at{' '}
            </Text>
            <Text code style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
              {registrationUrl}
            </Text>
            <span style={{ display: screens.sm === false ? 'block' : 'inline' }}>
              <Button
                type="link"
                size="small"
                icon={<CopyOutlined />}
                onClick={() => void copyRegistrationLink()}
              >
                {COPY_REGISTRATION_LINK}
              </Button>
            </span>
          </div>
        </>
      )}

      <UserForm open={createOpen} onClose={() => setCreateOpen(false)} />
    </div>
  )
}
