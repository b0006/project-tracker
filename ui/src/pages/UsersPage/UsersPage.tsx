import { useMemo, useState } from 'react'
import { Alert, Button, Flex, Space, Table, Tag, Tooltip, Typography, theme } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import type { TableColumnsType } from 'antd'
import { useSelector } from 'react-redux'
import {
  RoleTag,
  isLeadUser,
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

const { Title, Text, Link } = Typography

const NOT_SEEN_YET =
  "GitHub hasn't sent any activity from this handle yet. The account is matched by GitHub's numeric id the first time it shows up, so check the spelling if this stays."
const UNCONFIRMED_TIP = 'Not confirmed yet. Signing in with an email link sent to it confirms it.'
const SYSTEM_FOOTNOTE =
  "Work from GitHub accounts that aren't mapped to anyone is credited to the built-in GitHub account. It can't log in and isn't listed here."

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
  const { data, isFetching, isError, refetch } = useListUsersQuery()
  const [createOpen, setCreateOpen] = useState(false)

  const users = useMemo(() => [...(data ?? [])].sort(byActiveThenName), [data])
  const activeCount = users.filter((u) => u.is_active).length
  const activeLeadCount = users.filter((u) => u.is_active && isLeadUser(u)).length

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
      key: 'telegram',
      title: 'Telegram',
      width: 150,
      ellipsis: { showTitle: true },
      render: (_, u) => {
        if (!u.telegram_handle) return <Text type="secondary">—</Text>
        const handle = `@${u.telegram_handle}`
        return isValidTelegram(u.telegram_handle) ? (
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
      render: (_, u) => <RoleTag isLead={isLeadUser(u)} />,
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
              description="Create an account for each teammate, then send them their login message. They'll set their own password when they first log in."
              style={{ marginBottom: token.margin }}
            />
          )}
          <Table<User>
            rowKey="id"
            loading={isFetching}
            dataSource={users}
            columns={columns}
            pagination={false}
            scroll={{ x: 1300 }}
          />
          {/* U19: the built-in GitHub account is explained, not listed. */}
          <Text
            type="secondary"
            style={{ display: 'block', fontSize: token.fontSizeSM, marginTop: token.marginXS }}
          >
            {SYSTEM_FOOTNOTE}
          </Text>
        </>
      )}

      <UserForm open={createOpen} onClose={() => setCreateOpen(false)} />
    </div>
  )
}
