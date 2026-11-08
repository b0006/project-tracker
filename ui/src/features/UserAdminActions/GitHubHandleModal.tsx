import { useRef, useState } from 'react'
import { App, Button, Checkbox, Form, Input, Modal, Space, Typography, theme } from 'antd'
import { GithubOutlined } from '@ant-design/icons'
import { usePatchUserMutation, type User } from '@/entities/User'
import {
  InviteOutcomeAlert,
  isValidGithubHandle,
  normalizeGithubHandle,
  useGetGithubStatusQuery,
  type InviteResult,
} from '@/entities/GitHub'
import { errorMessage, getErrorCode } from '@/shared/api'

const { Text } = Typography

interface Props {
  user: User
  open: boolean
  onClose: () => void
}

interface FormValues {
  github_login?: string
  send_invite?: boolean
}

// The invite outcome after a save that asked for one (U17). The handle is saved in every case.
interface Outcome {
  invite: InviteResult
  login: string
  org: string
}

const HANDLE_EXTRA =
  'Their GitHub username. Tickets move when they push or open PRs either way; with the handle, the work is credited to them. A leading @ is fine.'
const CLEARING_NOTE =
  'Clearing it stops crediting their GitHub work to them. Past activity keeps its author.'

// Server codes that belong to the field (U16): shown under it, never as a toast.
const FIELD_CODES = new Set(['github_login_invalid', 'github_login_taken'])

/**
 * The lead's GitHub handle editor for one Users row (UI-SPEC Contract 5, U15–U17): the field is
 * pre-filled without the `@`, checked against GitHub's rule on the trimmed value with a leading
 * `@` stripped, and saved with `PATCH /users/{id}`. With a server token and a valid handle an
 * unchecked **Send an invite** checkbox appears; while the GitHub status loads, neither it nor
 * the no-token line shows. A save with an invite keeps the modal open on the outcome Alert and
 * the footer becomes Close. Esc and the mask close it unless the request is in flight.
 */
export const GitHubHandleModal = ({ user, open, onClose }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const [form] = Form.useForm<FormValues>()
  const [patchUser, { isLoading }] = usePatchUserMutation()
  const { data: status } = useGetGithubStatusQuery(undefined, { skip: !open })
  const [outcome, setOutcome] = useState<Outcome | null>(null)
  const submitting = useRef(false)
  const typed = Form.useWatch('github_login', form)
  const { name } = user
  const hasHandle = Boolean(user.github_login)

  // A fresh open never shows an old outcome, even if afterClose did not run (UserForm pattern).
  const [wasOpen, setWasOpen] = useState(open)
  if (open !== wasOpen) {
    setWasOpen(open)
    if (open && outcome) setOutcome(null)
  }

  // `typed` is undefined until the field mounts; the pre-filled value counts as typed.
  const login = normalizeGithubHandle(typed ?? user.github_login)
  const handleValid = login !== '' && isValidGithubHandle(login)
  const showInvite = handleValid && status?.token_configured === true
  const showNoToken = handleValid && status?.token_configured === false

  const handleSave = async () => {
    if (submitting.current) return
    let values: FormValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }
    const next = normalizeGithubHandle(values.github_login)
    const sendInvite = showInvite && values.send_invite === true && next !== ''
    const org = status?.org ?? ''
    submitting.current = true
    try {
      const res = await patchUser({
        userId: user.id,
        userPatchRequest: { github_login: next || null, ...(sendInvite ? { send_invite: true } : {}) },
      }).unwrap()
      if (res.invite) {
        setOutcome({ invite: res.invite, login: res.github_login ?? next, org })
        return
      }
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
      afterClose={() => setOutcome(null)}
      footer={
        outcome ? (
          <Button onClick={onClose}>Close</Button>
        ) : (
          <Space size={8}>
            <Button onClick={onClose} disabled={isLoading}>
              Close without saving
            </Button>
            <Button type="primary" loading={isLoading} onClick={() => void handleSave()}>
              Save GitHub handle
            </Button>
          </Space>
        )
      }
    >
      {outcome ? (
        <InviteOutcomeAlert invite={outcome.invite} login={outcome.login} org={outcome.org} />
      ) : (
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
                  const v = normalizeGithubHandle(value)
                  if (!v || isValidGithubHandle(v)) return Promise.resolve()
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
          {showInvite && (
            <Form.Item name="send_invite" valuePropName="checked">
              <Checkbox>Send an invite to {status.org} on GitHub</Checkbox>
            </Form.Item>
          )}
          {showNoToken && (
            <Text type="secondary" style={{ display: 'block', fontSize: token.fontSizeSM }}>
              Org invites need a GitHub token on the server. Invite them on GitHub instead.
            </Text>
          )}
        </Form>
      )}
    </Modal>
  )
}
