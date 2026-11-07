import { useEffect, useState } from 'react'
import { App, Button, Card, ColorPicker, Form, Input, Space, Table, Tag, Typography } from 'antd'
import { DeleteOutlined, PlusOutlined } from '@ant-design/icons'
import type { Color } from 'antd/es/color-picker'
import type { TableColumnsType } from 'antd'
import { useSelector } from 'react-redux'
import {
  selectUser,
  setUser,
  useChangePasswordMutation,
  usePatchUserMutation,
} from '@/entities/User'
import { setAccessToken } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import {
  useListApiTokensQuery,
  useRevokeApiTokenMutation,
  type ApiTokenListItem,
} from '@/entities/ApiToken'
import { IssueApiTokenModal } from '@/features/ApiTokens'
import { ThemeSwitcher } from '@/features/ThemeSwitcher'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Title, Text } = Typography

export const SettingsPage = () => {
  const { message, modal } = App.useApp()
  const me = useSelector(selectUser)
  const dispatch = useAppDispatch()
  const [patchUser, { isLoading: savingProfile }] = usePatchUserMutation()
  const [changePassword, { isLoading: changingPassword }] = useChangePasswordMutation()
  const { data: tokens = [], isLoading: loadingTokens } = useListApiTokensQuery()
  const [revoke] = useRevokeApiTokenMutation()
  const [issueOpen, setIssueOpen] = useState(false)

  const [profileForm] = Form.useForm<{ username: string; name: string }>()
  const [passwordForm] = Form.useForm<{ current_password: string; new_password: string }>()
  const [pendingColor, setPendingColor] = useState<string | undefined>(undefined)

  useEffect(() => {
    if (me) profileForm.setFieldsValue({ username: me.username, name: me.name })
  }, [me, profileForm])

  const saveAvatarColor = async (color: string | null) => {
    if (!me) return
    try {
      const updated = await patchUser({ userId: me.id, userPatchRequest: { avatar_color: color } }).unwrap()
      dispatch(setUser(updated))
      setPendingColor(undefined)
      message.success(color ? 'Avatar color saved' : 'Avatar color reset')
    } catch {
      message.error('Failed to save color')
    }
  }

  const saveProfile = async () => {
    if (!me) return
    const values = await profileForm.validateFields()
    try {
      const patch: { username?: string; name?: string } = {}
      if (values.username !== me.username) patch.username = values.username
      if (values.name !== me.name) patch.name = values.name
      if (Object.keys(patch).length === 0) {
        message.info('Nothing to save')
        return
      }
      const updated = await patchUser({ userId: me.id, userPatchRequest: patch }).unwrap()
      dispatch(setUser(updated))
      message.success('Profile updated')
    } catch (e: unknown) {
      const detail = (e as { data?: { detail?: string } })?.data?.detail
      message.error(typeof detail === 'string' ? detail : 'Profile update failed')
    }
  }

  const savePassword = async () => {
    if (!me) return
    const values = await passwordForm.validateFields()
    try {
      // The change bumps the session version, so every older token is dead. Keep the
      // fresh access token the response carries (the refresh cookie is rotated too).
      const res = await changePassword({
        changePasswordRequest: {
          current_password: values.current_password,
          new_password: values.new_password,
        },
      }).unwrap()
      setAccessToken(res.access_token)
      dispatch(setUser(res.user))
      passwordForm.resetFields()
      message.success('Password changed')
    } catch (e: unknown) {
      const detail = (e as { data?: { detail?: string } })?.data?.detail
      message.error(typeof detail === 'string' ? detail : 'Password change failed')
    }
  }

  const confirmRevoke = (t: ApiTokenListItem) => {
    modal.confirm({
      title: `Revoke "${t.name}"?`,
      content: 'The raw token will immediately stop working.',
      okText: 'Revoke',
      okButtonProps: { danger: true },
      onOk: async () => {
        await revoke(t.id).unwrap()
        message.success('Token revoked')
      },
    })
  }

  const tokenColumns: TableColumnsType<ApiTokenListItem> = [
    { title: 'Name', dataIndex: 'name', render: (n) => <Text strong>{n}</Text> },
    {
      title: 'Status',
      render: (_, t) =>
        t.revoked_at
          ? <Tag>revoked</Tag>
          : <Tag color="success">active</Tag>,
      width: 120,
    },
    {
      title: 'Created',
      dataIndex: 'created_at',
      render: (d: string) => new Date(d).toLocaleString(),
      width: 180,
    },
    {
      title: 'Last used',
      dataIndex: 'last_used_at',
      render: (d: string | null) => (d ? new Date(d).toLocaleString() : '—'),
      width: 180,
    },
    {
      title: '',
      render: (_, t) => (
        t.revoked_at
          ? <Text type="secondary">—</Text>
          : <Button danger size="small" icon={<DeleteOutlined />} onClick={() => confirmRevoke(t)}>
              Revoke
            </Button>
      ),
      width: 120,
    },
  ]

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Title level={3} style={{ marginBottom: 0 }}>Settings</Title>

      <Card title="Appearance" size="small">
        <Text type="secondary" style={{ display: 'block', marginBottom: 12 }}>
          Choose a theme. "System" follows your OS preference.
        </Text>
        <ThemeSwitcher />
      </Card>

      <Card title="Avatar color" size="small">
        <Text type="secondary" style={{ display: 'block', marginBottom: 12 }}>
          Pick a color for your avatar. Leave it as "auto" to use a color derived from your name.
        </Text>
        {me && (
          <Space size={16} align="center">
            <UserAvatar name={me.name} color={pendingColor ?? me.avatar_color} />
            <ColorPicker
              value={pendingColor ?? me.avatar_color ?? undefined}
              disabledAlpha
              showText
              onChange={(c: Color) => setPendingColor(c.toHexString())}
            />
            <Button
              type="primary"
              disabled={!pendingColor || pendingColor === me.avatar_color}
              loading={savingProfile}
              onClick={() => pendingColor && saveAvatarColor(pendingColor)}
            >
              Save
            </Button>
            <Button
              disabled={!me.avatar_color && !pendingColor}
              onClick={() => saveAvatarColor(null)}
            >
              Reset to auto
            </Button>
          </Space>
        )}
      </Card>

      <Card title="Profile" size="small">
        <Form form={profileForm} layout="vertical" style={{ maxWidth: 480 }}>
          <Form.Item label="Username (used for login)" name="username" rules={[{ required: true, max: 320 }]}>
            <Input />
          </Form.Item>
          <Form.Item label="Display name" name="name" rules={[{ required: true, max: 200 }]}>
            <Input />
          </Form.Item>
          <Button type="primary" onClick={saveProfile} loading={savingProfile}>
            Save profile
          </Button>
        </Form>
      </Card>

      <Card title="Change password" size="small">
        <Form form={passwordForm} layout="vertical" style={{ maxWidth: 480 }}>
          <Form.Item
            label="Current password"
            name="current_password"
            rules={[{ required: true, message: 'Enter your current password' }]}
          >
            <Input.Password autoComplete="current-password" />
          </Form.Item>
          <Form.Item
            label="New password"
            name="new_password"
            rules={[{ required: true, min: 10, max: 200, message: 'Use at least 10 characters' }]}
          >
            <Input.Password autoComplete="new-password" />
          </Form.Item>
          <Button type="primary" onClick={savePassword} loading={changingPassword}>
            Change password
          </Button>
        </Form>
      </Card>

      <Card
        title="API tokens"
        size="small"
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setIssueOpen(true)}>
            Issue token
          </Button>
        }
      >
        <Text type="secondary" style={{ display: 'block', marginBottom: 12 }}>
          Long-lived bearer tokens for scripts / Claude Code. Revoke any time.
        </Text>
        <Table<ApiTokenListItem>
          rowKey="id"
          loading={loadingTokens}
          dataSource={tokens}
          columns={tokenColumns}
          pagination={false}
        />
        <IssueApiTokenModal open={issueOpen} onClose={() => setIssueOpen(false)} />
      </Card>
    </Space>
  )
}
