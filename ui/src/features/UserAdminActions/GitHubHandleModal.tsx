import { useRef } from 'react'
import { App, Button, Form, Input, Modal, Space } from 'antd'
import { GithubOutlined } from '@ant-design/icons'
import { usePatchUserMutation, type User } from '@/entities/User'
import { isValidGithubHandle, normalizeGithubHandle } from '@/entities/GitHub'
import { errorMessage, getErrorCode } from '@/shared/api'

interface Props {
  user: User
  open: boolean
  onClose: () => void
}

interface FormValues {
  github_login?: string
}

const HANDLE_EXTRA =
  'Their GitHub username. Tickets move when they push or open PRs either way; with the handle, the work is credited to them. A leading @ is fine.'
const CLEARING_NOTE =
  'Clearing it stops crediting their GitHub work to them. Past activity keeps its author.'

// Server codes that belong to the field (U16): shown under it, never as a toast.
const FIELD_CODES = new Set(['github_login_invalid', 'github_login_taken'])

/**
 * The lead's GitHub handle editor for one Users row (UI-SPEC Contract 5, U15, U16): the field is
 * pre-filled without the `@`, checked against GitHub's rule on the trimmed value with a leading
 * `@` stripped, and saved with `PATCH /users/{id}`. Esc and the mask close it unless the request
 * is in flight (the UserForm pattern).
 */
export const GitHubHandleModal = ({ user, open, onClose }: Props) => {
  const { message } = App.useApp()
  const [form] = Form.useForm<FormValues>()
  const [patchUser, { isLoading }] = usePatchUserMutation()
  const submitting = useRef(false)
  const { name } = user
  const hasHandle = Boolean(user.github_login)

  const handleSave = async () => {
    if (submitting.current) return
    let values: FormValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }
    const login = normalizeGithubHandle(values.github_login)
    submitting.current = true
    try {
      const res = await patchUser({
        userId: user.id,
        userPatchRequest: { github_login: login || null },
      }).unwrap()
      message.success(
        res.github_login ? `GitHub handle saved for ${name}.` : `GitHub handle removed for ${name}.`,
      )
      onClose()
    } catch (e: unknown) {
      const code = getErrorCode(e)
      if (code !== undefined && FIELD_CODES.has(code)) {
        form.setFields([{ name: 'github_login', errors: [errorMessage(code)] }])
      } else {
        message.error(errorMessage(code))
      }
    } finally {
      submitting.current = false
    }
  }

  return (
    <Modal
      open={open}
      title={`GitHub handle for ${name}`}
      onCancel={onClose}
      closable={!isLoading}
      maskClosable={!isLoading}
      keyboard={!isLoading}
      destroyOnHidden
      footer={
        <Space size={8}>
          <Button onClick={onClose} disabled={isLoading}>
            Close without saving
          </Button>
          <Button type="primary" loading={isLoading} onClick={() => void handleSave()}>
            Save GitHub handle
          </Button>
        </Space>
      }
    >
      <Form
        form={form}
        layout="vertical"
        preserve={false}
        initialValues={{ github_login: user.github_login ?? '' }}
      >
        <Form.Item
          label="GitHub handle"
          name="github_login"
          extra={hasHandle ? CLEARING_NOTE : HANDLE_EXTRA}
          rules={[
            {
              validator: (_, value: string | undefined) => {
                const login = normalizeGithubHandle(value)
                if (!login || isValidGithubHandle(login)) return Promise.resolve()
                return Promise.reject(new Error(errorMessage('github_login_invalid')))
              },
            },
          ]}
        >
          <Input
            autoFocus
            prefix={<GithubOutlined />}
            placeholder="ivan-dev"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            onPressEnter={() => void handleSave()}
          />
        </Form.Item>
      </Form>
    </Modal>
  )
}
