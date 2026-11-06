import { App, Form, Input, Modal } from 'antd'
import { useEffect } from 'react'
import { useCreateUserMutation } from '@/entities/User'

interface Props {
  open: boolean
  onClose: () => void
}

interface FormValues {
  username: string
  name: string
  password: string
}

export const UserForm = ({ open, onClose }: Props) => {
  const { message } = App.useApp()
  const [form] = Form.useForm<FormValues>()
  const [createUser, { isLoading }] = useCreateUserMutation()

  useEffect(() => {
    if (open) form.resetFields()
  }, [open, form])

  const handleSubmit = async () => {
    const values = await form.validateFields()
    try {
      await createUser(values).unwrap()
      message.success(`Created ${values.username}`)
      onClose()
    } catch (e: unknown) {
      const detail = (e as { data?: { detail?: string } })?.data?.detail
      message.error(typeof detail === 'string' ? detail : 'Failed to create user')
    }
  }

  return (
    <Modal
      open={open}
      onCancel={onClose}
      onOk={handleSubmit}
      okText="Create"
      title="New user"
      confirmLoading={isLoading}
      destroyOnClose
    >
      <Form form={form} layout="vertical">
        <Form.Item label="Username" name="username" rules={[{ required: true, min: 1, max: 320 }]}>
          <Input autoFocus placeholder="claude" />
        </Form.Item>
        <Form.Item label="Name" name="name" rules={[{ required: true, min: 1, max: 200 }]}>
          <Input placeholder="Claude Code" />
        </Form.Item>
        <Form.Item label="Password" name="password" rules={[{ required: true, min: 8, max: 200 }]}>
          <Input.Password placeholder="At least 8 characters" />
        </Form.Item>
      </Form>
      <div style={{ fontSize: 12, color: '#999' }}>
        Every user has full admin access — no roles. Share the password securely.
      </div>
    </Modal>
  )
}
