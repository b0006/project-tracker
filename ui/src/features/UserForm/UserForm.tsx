import { useRef, useState } from 'react'
import { App, Button, Checkbox, Form, Input, Modal, Radio, Space, Typography, theme } from 'antd'
import { GithubOutlined, MailOutlined } from '@ant-design/icons'
import {
  buildLoginMessage,
  EMAIL_MAX,
  isValidTelegram,
  normalizeEmail,
  normalizeTelegram,
  useCreateUserMutation,
} from '@/entities/User'
import {
  InviteOutcomeAlert,
  isValidGithubHandle,
  normalizeGithubHandle,
  useGetGithubStatusQuery,
  type InviteResult,
} from '@/entities/GitHub'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'
import { OneTimeSecret } from '@/shared/ui/OneTimeSecret'

const { Text } = Typography

interface Props {
  open: boolean
  onClose: () => void
}

interface FormValues {
  username: string
  name: string
  role: 'member' | 'lead'
  email?: string
  telegram_handle?: string
  github_login?: string
  send_invite?: boolean
}

// The one-time reveal. Component state only: never Redux, the RTK cache, the URL or storage.
interface Reveal {
  name: string
  username: string
  password: string
  // The org invite outcome (U17), shown above the password. Never holds the password.
  invite: { result: InviteResult; login: string; org: string } | null
}

// D-19, checked on the trimmed value (the trimmed value is what gets sent).
const USERNAME_RE = /^[A-Za-z0-9._-]{2,32}$/

// Codes that belong to a field: shown under it, never as a toast.
const FIELD_OF_CODE: Record<string, keyof FormValues> = {
  username_taken: 'username',
  username_invalid: 'username',
  github_login_taken: 'github_login',
  github_login_invalid: 'github_login',
  email_taken: 'email',
  email_invalid: 'email',
  telegram_taken: 'telegram_handle',
  telegram_invalid: 'telegram_handle',
}

/**
 * Create account (UI-SPEC "Create account modal", §3): one modal with two steps, form → reveal,
 * like IssueApiTokenModal. The ternary below swaps the props of the same Modal in place. While
 * the temporary password shows, the only exit is "I've saved the password".
 *
 * The optional Email and Telegram (D-02) follow Display name and go with the create request only
 * when filled, with the registration-page rules and their server codes under the fields.
 *
 * The optional GitHub handle (U15–U17) goes with the create request, and with a server token and
 * a valid handle an unchecked invite checkbox appears (nothing while the GitHub status loads, the
 * no-token line without a token). The invite outcome sits at the top of the reveal step.
 */
export const UserForm = ({ open, onClose }: Props) => {
  const { t, language } = useLanguageContext()
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const [form] = Form.useForm<FormValues>()
  const [createUser, { isLoading }] = useCreateUserMutation()
  const { data: status } = useGetGithubStatusQuery(undefined, { skip: !open })
  const typedHandle = normalizeGithubHandle(Form.useWatch('github_login', form))
  const handleValid = typedHandle !== '' && isValidGithubHandle(typedHandle)
  const showInvite = handleValid && status?.token_configured === true
  const showNoToken = handleValid && status?.token_configured === false
  const [reveal, setReveal] = useState<Reveal | null>(null)
  const submitting = useRef(false)

  // Defensive: a fresh open never shows an old secret, even if afterClose did not run. The form
  // itself starts empty because the Modal destroys its body when hidden and the Form drops
  // unmounted values. (State adjusted during render, not in an effect.)
  const [wasOpen, setWasOpen] = useState(open)
  if (open !== wasOpen) {
    setWasOpen(open)
    if (open && reveal) setReveal(null)
  }

  const handleSubmit = async () => {
    if (submitting.current) return
    // Taken before validation: two Enters (or Enter and a click) never both get past it.
    submitting.current = true
    try {
      // A failed validation already shows its field errors; it is not an error to report.
      const values = await form.validateFields().catch(() => null)
      if (!values) return
      const githubLogin = normalizeGithubHandle(values.github_login)
      // D-02: sent only when filled; a lead-set email is saved unconfirmed and no mail goes out.
      const email = normalizeEmail(values.email)
      const telegram = normalizeTelegram(values.telegram_handle)
      const sendInvite = showInvite && values.send_invite === true && githubLogin !== ''
      const org = status?.org ?? ''
      const req = createUser({
        userCreateRequest: {
          username: values.username.trim(),
          name: values.name.trim(),
          role: values.role,
          ...(email ? { email } : {}),
          ...(telegram ? { telegram_handle: telegram } : {}),
          ...(githubLogin ? { github_login: githubLogin } : {}),
          ...(sendInvite ? { send_invite: true } : {}),
        },
      })
      // Read the result once, then drop it from the mutation cache. Reset through the request's
      // own handle: the hook's `reset` is a closure from an earlier render and would be a no-op.
      const res = await req.unwrap().finally(() => req.reset())
      setReveal({
        name: res.user.name,
        username: res.user.username,
        password: res.temporary_password,
        invite: res.invite
          ? { result: res.invite, login: res.user.github_login ?? githubLogin, org }
          : null,
      })
    } catch (e: unknown) {
      const code = getErrorCode(e)
      if (code !== undefined && Object.hasOwn(FIELD_OF_CODE, code)) {
        form.setFields([{ name: FIELD_OF_CODE[code], errors: [errorMessage(code, language)] }])
      } else {
        message.error(errorMessage(code, language))
      }
    } finally {
      submitting.current = false
    }
  }

  return reveal ? (
    <Modal
      open={open}
      title={t('users.createdTitle', { name: reveal.name })}
      closable={false}
      maskClosable={false}
      keyboard={false}
      destroyOnHidden
      afterClose={() => setReveal(null)}
      footer={
        <Button type="primary" onClick={onClose}>
          {t('users.savedPassword')}
        </Button>
      }
    >
      {reveal.invite && (
        <InviteOutcomeAlert
          invite={reveal.invite.result}
          login={reveal.invite.login}
          org={reveal.invite.org}
          style={{ marginBottom: token.marginMD }}
        />
      )}
      <OneTimeSecret
        value={reveal.password}
        label={t('password.temporaryPassword')}
        warningTitle={t('users.copyPasswordNow')}
        warningBody={t('users.createdRevealBody', { name: reveal.name })}
        copyLabel={t('users.copyPassword')}
        copiedMessage={t('users.passwordCopied')}
        copyFailedMessage={t('users.copyPasswordFailed')}
        details={
          <Text>
            {t('profile.username')}:{' '}
            <Text code>{reveal.username}</Text>
          </Text>
        }
        extraCopy={{
          label: t('users.copyLoginMessage'),
          text: buildLoginMessage(reveal.username, reveal.password, language),
          copiedMessage: t('users.loginMessageCopied'),
        }}
      />
    </Modal>
  ) : (
    <Modal
      open={open}
      title={t('users.createAccount')}
      onCancel={onClose}
      // No way out while the request is in flight: closing now would hide the reveal that the
      // response opens, and the new account's temporary password would never be seen.
      closable={!isLoading}
      maskClosable={!isLoading}
      keyboard={!isLoading}
      destroyOnHidden
      footer={
        <Space size={8}>
          <Button onClick={onClose} disabled={isLoading}>
            {t('users.cancel')}
          </Button>
          <Button type="primary" loading={isLoading} onClick={() => void handleSubmit()}>
            {t('users.createAccount')}
          </Button>
        </Space>
      }
    >
      <Form
        form={form}
        name="create-account"
        layout="vertical"
        preserve={false}
        initialValues={{ role: 'member' }}
      >
        <Form.Item
          label={t('profile.username')}
          name="username"
          extra={t('users.usernameExtra')}
          rules={[
            {
              validator: (_, value: string | undefined) => {
                const trimmed = (value ?? '').trim()
                if (!trimmed) return Promise.reject(new Error(t('profile.usernameRequired')))
                if (!USERNAME_RE.test(trimmed))
                  return Promise.reject(new Error(t('profile.usernameInvalid')))
                return Promise.resolve()
              },
            },
          ]}
        >
          <Input
            autoFocus
            placeholder="andrey"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            onPressEnter={() => void handleSubmit()}
          />
        </Form.Item>
        <Form.Item
          label={t('profile.displayName')}
          name="name"
          rules={[
            { required: true, whitespace: true, message: t('profile.displayNameRequired') },
            { max: 200, message: t('profile.displayNameMax') },
          ]}
        >
          <Input placeholder="Andrey Petrov" onPressEnter={() => void handleSubmit()} />
        </Form.Item>
        <Form.Item
          label={t('users.emailOptional')}
          name="email"
          extra={t('users.createEmailExtra')}
          rules={[
            { type: 'email', transform: (v?: string) => v?.trim(), message: t('profile.emailInvalid') },
            { max: EMAIL_MAX, transform: (v?: string) => v?.trim(), message: t('profile.emailInvalid') },
          ]}
        >
          <Input
            prefix={<MailOutlined />}
            type="email"
            placeholder="andrey@example.com"
            autoComplete="off"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            onPressEnter={() => void handleSubmit()}
          />
        </Form.Item>
        <Form.Item
          label={t('users.telegramOptional')}
          name="telegram_handle"
          extra={t('users.telegramExtra')}
          rules={[
            {
              validator: (_, value: string | undefined) => {
                const handle = normalizeTelegram(value)
                if (handle === null || isValidTelegram(handle)) return Promise.resolve()
                return Promise.reject(new Error(t('profile.telegramInvalid')))
              },
            },
          ]}
        >
          <Input
            placeholder="@ivan_petrov"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            onPressEnter={() => void handleSubmit()}
          />
        </Form.Item>
        <Form.Item
          label={t('users.githubOptional')}
          name="github_login"
          extra={t('users.handleExtra')}
          rules={[
            {
              validator: (_, value: string | undefined) => {
                const v = normalizeGithubHandle(value)
                if (!v || isValidGithubHandle(v)) return Promise.resolve()
                return Promise.reject(new Error(errorMessage('github_login_invalid', language)))
              },
            },
          ]}
        >
          <Input
            prefix={<GithubOutlined />}
            placeholder="ivan-dev"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            onPressEnter={() => void handleSubmit()}
          />
        </Form.Item>
        {showInvite && (
          <Form.Item name="send_invite" valuePropName="checked">
            <Checkbox>{t('users.inviteCheck', { org: status.org })}</Checkbox>
          </Form.Item>
        )}
        {showNoToken && (
          <Text
            type="secondary"
            style={{ display: 'block', fontSize: token.fontSizeSM, marginBottom: token.marginMD }}
          >
            {t('users.inviteNoToken')}
          </Text>
        )}
        <Form.Item label={t('users.colRole')} name="role" extra={t('users.roleExtra')}>
          <Radio.Group
            options={[
              { label: t('users.roleOptionMember'), value: 'member' },
              { label: t('users.roleOptionLead'), value: 'lead' },
            ]}
          />
        </Form.Item>
      </Form>
    </Modal>
  )
}
