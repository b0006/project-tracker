import { useEffect, useRef, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Card,
  ColorPicker,
  Divider,
  Form,
  Input,
  Space,
  Table,
  Tag,
  Typography,
  theme,
} from 'antd'
import { DeleteOutlined, PlusOutlined } from '@ant-design/icons'
import type { Color } from 'antd/es/color-picker'
import type { InputRef, RefSelectProps, TableColumnsType } from 'antd'
import { useSelector } from 'react-redux'
import { useLocation } from 'react-router-dom'
import {
  isLeadUser,
  isSubLead,
  LINK_SESSION_ENDED,
  RoleTag,
  selectUser,
  setUser,
  usePatchUserMutation,
  type UserPatchRequest,
} from '@/entities/User'
import { errorMessage, getErrorCode, useLinkSession } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { useAppDispatch } from '@/shared/lib/hooks'
import {
  useListApiTokensQuery,
  useRevokeApiTokenMutation,
  type ApiTokenListItem,
} from '@/entities/ApiToken'
import { IssueApiTokenModal } from '@/features/ApiTokens'
import { ChangePasswordForm } from '@/features/ChangePassword'
import { ConnectTelegram } from '@/features/ConnectTelegram'
import { EditMeetingPrefs } from '@/features/EditMeetingPrefs'
import { SubscribeCalendar } from '@/features/SubscribeCalendar'
import {
  CONTACT_FIELD_OF_CODE,
  contactPatch,
  emailDiffers,
  ProfileContactFields,
  ProfileTimeZoneField,
  profileZoneOf,
  type ContactValues,
} from '@/features/EditProfile'
import { ThemeSwitcher } from '@/features/ThemeSwitcher'
import { ResendConfirmationButton } from '@/features/VerifyEmail'
import { HEADER_HEIGHT } from '@/shared/const/layout'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Title, Text } = Typography

// D-19: trimmed, 2–32 of [A-Za-z0-9._-]. Checked only when the username changes, so an
// unchanged legacy username (e.g. with a space) never blocks a display-name edit.
const USERNAME_RE = /^[A-Za-z0-9._-]{2,32}$/
const USERNAME_INVALID = 'Use 2–32 letters, numbers, dots, dashes or underscores.'
// Server codes shown under the Username field instead of as a toast.
const USERNAME_CODES = new Set(['username_taken', 'username_invalid'])

type ProfileValues = { username: string; name: string; timezone?: string | null } & ContactValues

export const SettingsPage = () => {
  const { message, modal } = App.useApp()
  const me = useSelector(selectUser)
  const dispatch = useAppDispatch()
  const [patchUser, { isLoading: savingProfile }] = usePatchUserMutation()
  const { data: tokens = [], isLoading: loadingTokens } = useListApiTokensQuery()
  const [revoke] = useRevokeApiTokenMutation()
  const [issueOpen, setIssueOpen] = useState(false)
  // The fresh-link window (D-10): while open, the password card skips the current password.
  const link = useLinkSession()
  const { token } = theme.useToken()
  const location = useLocation()
  const passwordCardRef = useRef<HTMLDivElement>(null)
  const newPasswordRef = useRef<InputRef>(null)
  const hasMe = me != null

  // /settings#password (the link-session banner's target, U32): once the card is there, scroll it
  // in below the fixed header (its scroll-margin-top) and put the cursor in New password. Done
  // once per visit, so a re-render (a refetch of me) never yanks the page back to the card.
  const landedOnPassword = useRef(false)
  useEffect(() => {
    if (landedOnPassword.current || !hasMe || location.hash !== '#password') return
    landedOnPassword.current = true
    passwordCardRef.current?.scrollIntoView({ block: 'start' })
    newPasswordRef.current?.focus({ preventScroll: true })
  }, [hasMe, location.hash])

  // /settings#telegram (the team chat modal's "connect your own Telegram first", UI-SPEC Contract
  // 2): the same once-per-visit scroll, below the fixed header. Nothing to focus: the card loads
  // its own status.
  const telegramCardRef = useRef<HTMLDivElement>(null)
  const landedOnTelegram = useRef(false)
  useEffect(() => {
    if (landedOnTelegram.current || !hasMe || location.hash !== '#telegram') return
    landedOnTelegram.current = true
    telegramCardRef.current?.scrollIntoView({ block: 'start' })
  }, [hasMe, location.hash])

  // /settings#meetings (Phase 7 UI-SPEC Contract 9): the Meetings card, the same once-per-visit
  // scroll below the fixed header. Nothing to focus: the card loads its own settings.
  const meetingsCardRef = useRef<HTMLDivElement>(null)
  const landedOnMeetings = useRef(false)
  useEffect(() => {
    if (landedOnMeetings.current || !hasMe || location.hash !== '#meetings') return
    landedOnMeetings.current = true
    meetingsCardRef.current?.scrollIntoView({ block: 'start' })
  }, [hasMe, location.hash])

  // /settings#timezone (UI-SPEC Contract 3, U46): the Profile card's zone field, scrolled in below
  // the fixed header and its Select focused, once per visit, as #password does.
  const timezoneFieldRef = useRef<HTMLDivElement>(null)
  const timezoneSelectRef = useRef<RefSelectProps>(null)
  const landedOnTimezone = useRef(false)
  useEffect(() => {
    if (landedOnTimezone.current || !hasMe || location.hash !== '#timezone') return
    landedOnTimezone.current = true
    timezoneFieldRef.current?.scrollIntoView({ block: 'start' })
    timezoneSelectRef.current?.focus({ preventScroll: true })
  }, [hasMe, location.hash])

  const [profileForm] = Form.useForm<ProfileValues>()
  const [pendingColor, setPendingColor] = useState<string | undefined>(undefined)
  // The server asked for the current password on an email change the UI sent without it: its
  // window closed before ours (clock skew, a request at the boundary). From then on the Profile
  // form asks for the password, as the Change password card does.
  const [profileSessionEnded, setProfileSessionEnded] = useState(false)
  const profileLinkOpen = link != null && !profileSessionEnded

  // The field mounts on the render after the refusal; its error is set once it exists.
  useEffect(() => {
    if (profileSessionEnded) {
      profileForm.setFields([{ name: 'current_password', errors: [LINK_SESSION_ENDED] }])
    }
  }, [profileSessionEnded, profileForm])

  // Seed the profile form from `me`, keyed on the values, not the object: `me` gets a new
  // reference on every refetch and after an avatar-color save. A field the user is editing is
  // never overwritten, so unsaved typing survives (WR-UI-08). Seeded through `setFields` with
  // `touched: false`, because `setFieldsValue` marks fields touched in this form version.
  const meId = me?.id
  const meUsername = me?.username
  const meName = me?.name
  const meEmail = me?.email ?? ''
  const meTelegram = me?.telegram_handle ?? ''
  // The zone field holds null for the team default (D-03), else the saved name.
  const meZone = me ? profileZoneOf(me) : null
  useEffect(() => {
    if (meId === undefined) return
    const seed = (
      name: 'username' | 'name' | 'email' | 'telegram_handle' | 'timezone',
      value: string | null | undefined,
    ) => (profileForm.isFieldTouched(name) ? [] : [{ name, value, touched: false }])
    profileForm.setFields([
      ...seed('username', meUsername),
      ...seed('name', meName),
      ...seed('email', meEmail),
      ...seed('telegram_handle', meTelegram),
      ...seed('timezone', meZone),
    ])
  }, [meId, meUsername, meName, meEmail, meTelegram, meZone, profileForm])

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
    // A failed validation already shows its field errors; it is not an error to report.
    const values = await profileForm.validateFields().catch(() => null)
    if (!values) return
    try {
      // One PATCH with only the changed fields; the contact part adds the current password only
      // for a different address (D-03).
      const patch: UserPatchRequest = contactPatch(values, me)
      const username = values.username.trim()
      if (username !== me.username) patch.username = username
      if (values.name !== me.name) patch.name = values.name
      // The zone only when it changed; null goes back to the team default (U43).
      const zone = values.timezone ?? null
      if (values.timezone !== undefined && zone !== profileZoneOf(me)) patch.timezone = zone
      if (Object.keys(patch).length === 0) {
        message.info('Nothing to save')
        return
      }
      const updated = await patchUser({ userId: me.id, userPatchRequest: patch }).unwrap()
      // Saved: the fields hold the server's values again and count as untouched. The current
      // password field unmounts with the address now equal to the saved one, and drops its value.
      profileForm.setFields([
        { name: 'username', value: updated.username, touched: false },
        { name: 'name', value: updated.name, touched: false },
        { name: 'email', value: updated.email ?? '', touched: false },
        { name: 'telegram_handle', value: updated.telegram_handle ?? '', touched: false },
        { name: 'timezone', value: profileZoneOf(updated), touched: false },
      ])
      dispatch(setUser(updated))
      const newAddress = patch.email && emailDiffers(patch.email, me.email) ? patch.email : null
      message.success(
        newAddress ? `Profile updated. Check ${newAddress} to confirm your new address.` : 'Profile updated',
      )
    } catch (e: unknown) {
      const code = getErrorCode(e)
      const field =
        code === undefined
          ? undefined
          : USERNAME_CODES.has(code)
            ? 'username'
            : code === 'invalid_timezone'
              ? 'timezone'
              : Object.hasOwn(CONTACT_FIELD_OF_CODE, code)
                ? CONTACT_FIELD_OF_CODE[code]
                : undefined
      // The current password field is not there inside the link window; if the server still
      // asks for it, the window closed on the server first: the field appears with its error.
      if (field === 'current_password' && profileLinkOpen) {
        setProfileSessionEnded(true)
      } else if (field) {
        profileForm.setFields([{ name: field, errors: [errorMessage(code)] }])
      } else {
        message.error(errorMessage(code))
      }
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

  // Default-size cards: 24px body padding, per the UI-SPEC spacing table (the small card's 12px is
  // the token D25 dropped).
  return (
    <Space orientation="vertical" size={16} style={{ width: '100%' }}>
      <Title level={3} style={{ marginBottom: 0 }}>Settings</Title>

      <Card title="Appearance">
        <Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>
          Choose a theme. "System" follows your OS preference.
        </Text>
        <ThemeSwitcher />
      </Card>

      <Card title="Avatar color">
        <Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>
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

      <Card title="Profile">
        {me && (
          <Space size={8} align="center" wrap style={{ marginBottom: 16 }}>
            <Text strong>Role:</Text>
            <RoleTag isLead={isLeadUser(me)} subLead={isSubLead(me)} />
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              Roles are managed by a lead on the Users page.
            </Text>
          </Space>
        )}
        {/* name="profile": field ids get a prefix, so this form's Current password never shares an
            id with the Change password card's. */}
        <Form form={profileForm} name="profile" layout="vertical" style={{ maxWidth: 480 }}>
          <Form.Item
            label="Username"
            name="username"
            extra="Used to log in. 2–32 letters, numbers, dots, dashes or underscores. Letter case is ignored."
            rules={[
              { required: true, whitespace: true, message: 'Enter a username.' },
              {
                validator: (_, value: string | undefined) => {
                  const trimmed = (value ?? '').trim()
                  if (!trimmed || trimmed === me?.username || USERNAME_RE.test(trimmed)) {
                    return Promise.resolve()
                  }
                  return Promise.reject(new Error(USERNAME_INVALID))
                },
              },
            ]}
          >
            <Input autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
          </Form.Item>
          <Form.Item
            label="Display name"
            name="name"
            rules={[
              { required: true, whitespace: true, message: 'Enter a display name.' },
              { max: 200, message: 'Use at most 200 characters.' },
            ]}
          >
            <Input />
          </Form.Item>
          {me && (
            <ProfileContactFields
              me={me}
              linkWindowOpen={profileLinkOpen}
              resendSlot={
                me.email ? <ResendConfirmationButton email={me.email} size="small" type="link" /> : null
              }
            />
          )}
          {me && (
            <ProfileTimeZoneField me={me} anchorRef={timezoneFieldRef} selectRef={timezoneSelectRef} />
          )}
          <Button type="primary" onClick={saveProfile} loading={savingProfile}>
            Save profile
          </Button>
        </Form>
      </Card>

      {/* id="telegram": the /settings#telegram target (T3), next to the Telegram handle above. */}
      <Card
        id="telegram"
        ref={telegramCardRef}
        title="Telegram"
        style={{ scrollMarginTop: HEADER_HEIGHT + token.margin }}
      >
        <ConnectTelegram />
      </Card>

      {/* id="meetings": the /settings#meetings target (D-17, D-23, D-26, U33): the reminder
          switches, then the calendar subscription. */}
      <Card
        id="meetings"
        ref={meetingsCardRef}
        title="Meetings"
        style={{ scrollMarginTop: HEADER_HEIGHT + token.margin }}
      >
        <EditMeetingPrefs />
        <Divider />
        <SubscribeCalendar />
      </Card>

      {/* id="password": the /settings#password target of the link-session banner (U32). */}
      <Card
        id="password"
        ref={passwordCardRef}
        title="Change password"
        style={{ scrollMarginTop: HEADER_HEIGHT + token.margin }}
      >
        <Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>
          Changing your password logs you out on every other device and browser. Your API tokens
          keep working; revoke them below if you need to.
        </Text>
        {link && (
          <Alert
            type="info"
            style={{ marginBottom: 16, maxWidth: 480 }}
            title={`You signed in with an email link, so you can set a new password without the current one until ${formatTimestamp(link.until.toISOString())}.`}
          />
        )}
        {me && (
          <ChangePasswordForm
            mode="settings"
            username={me.username}
            currentOptional={link != null}
            newPasswordRef={newPasswordRef}
            onSuccess={() => message.success('Password changed. Other devices have been logged out.')}
          />
        )}
      </Card>

      <Card
        title="API tokens"
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setIssueOpen(true)}>
            Issue token
          </Button>
        }
      >
        <Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>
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
