import { App, Form, Input, Modal, Typography } from 'antd'
import { useEffect } from 'react'
import { useCreateUserMutation } from '@/entities/User'

interface Props {
  open: boolean
  onClose: () => void
}

interface FormValues {
  username: string
  name: string
}

export const UserForm = ({ open, onClose }: Props) => {
  const { message, modal } = App.useApp()
  const [form] = Form.useForm<FormValues>()
  const [createUser, { isLoading }] = useCreateUserMutation()

  useEffect(() => {
    if (open) form.resetFields()
  }, [open, form])

  const handleSubmit = async () => {
    const values = await form.validateFields()
    try {
      const res = await createUser({
        userCreateRequest: { username: values.username, name: values.name },
      }).unwrap()
      onClose()
      // Interim reveal of the one-time password; plan 01-08 replaces it with OneTimeSecret.
      modal.info({
        title: `Created ${res.user.username}`,
        content: (
          <div>
            <p>Send this temporary password to {res.user.name}. It is shown only once, and they
              must change it at first sign-in.</p>
            <Typography.Text code copyable>
              {res.temporary_password}
            </Typography.Text>
          </div>
        ),
        okText: 'Done',
      })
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
        <Form.Item label="Username" name="username" rules={[{ required: true, min: 1, max: 64 }]}>
          <Input autoFocus placeholder="claude" />
        </Form.Item>
        <Form.Item label="Name" name="name" rules={[{ required: true, min: 1, max: 200 }]}>
          <Input placeholder="Claude Code" />
        </Form.Item>
      </Form>
      <div style={{ fontSize: 12, color: '#999' }}>
        A one-time temporary password is generated for the new member.
      </div>
    </Modal>
  )
}
