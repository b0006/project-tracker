import { useState } from 'react'
import { App, Button, Space, Table, Tag, Typography } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import type { TableColumnsType } from 'antd'
import {
  selectUser,
  useDeactivateUserMutation,
  useListUsersQuery,
  type User,
} from '@/entities/User'
import { useSelector } from 'react-redux'
import { UserForm } from '@/features/UserForm'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Title, Text } = Typography

export const UsersPage = () => {
  const { message, modal } = App.useApp()
  const me = useSelector(selectUser)
  const { data: users = [], isLoading } = useListUsersQuery()
  const [deactivate] = useDeactivateUserMutation()
  const [createOpen, setCreateOpen] = useState(false)

  const confirmDeactivate = (u: User) => {
    modal.confirm({
      title: `Deactivate ${u.name}?`,
      content: 'Login + API tokens will stop working. You can re-activate via API.',
      okText: 'Deactivate',
      okButtonProps: { danger: true },
      onOk: async () => {
        await deactivate({ userId: u.id }).unwrap()
        message.success(`Deactivated ${u.name}`)
      },
    })
  }

  const columns: TableColumnsType<User> = [
    {
      title: '',
      width: 50,
      render: (_, u) => <UserAvatar name={u.name} color={u.avatar_color} />,
    },
    { title: 'Name', dataIndex: 'name', render: (n) => <Text strong>{n}</Text> },
    { title: 'Username', dataIndex: 'username' },
    {
      title: 'Status',
      dataIndex: 'is_active',
      width: 120,
      render: (a) => <Tag color={a ? 'success' : 'default'}>{a ? 'active' : 'inactive'}</Tag>,
    },
    {
      title: '',
      width: 140,
      render: (_, u) => (
        u.is_active && u.id !== me?.id
          ? <Button danger size="small" onClick={() => confirmDeactivate(u)}>Deactivate</Button>
          : <Text type="secondary">—</Text>
      ),
    },
  ]

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>Users</Title>
        <Space>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
            New user
          </Button>
        </Space>
      </div>
      <Table<User>
        rowKey="id"
        loading={isLoading}
        dataSource={users}
        columns={columns}
        pagination={false}
      />
      <UserForm open={createOpen} onClose={() => setCreateOpen(false)} />
    </div>
  )
}
