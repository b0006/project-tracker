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
import { useLanguageContext } from '@/shared/lib/language'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Title, Text } = Typography

// D-19: trimmed, 2–32 of [A-Za-z0-9._-]. Checked only when the username changes, so an
// unchanged legacy username (e.g. with a space) never blocks a display-name edit.
const USERNAME_RE = /^[A-Za-z0-9._-]{2,32}$/
// Server codes shown under the Username field instead of as a toast.
const USERNAME_CODES = new Set(['username_taken', 'username_invalid'])

type ProfileValues = { username: string; name: string; timezone?: string | null } & ContactValues

export const SettingsPage = () => {
  const { message, modal } = App.useApp()
  const { language, t } = useLanguageContext()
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
  const sessionEndedCopy = t('profile.sessionEnded')
  useEffect(() => {
    if (profileSessionEnded) {
      profileForm.setFields([{ name: 'current_password', errors: [sessionEndedCopy] }])
    }
  }, [profileSessionEnded, profileForm, sessionEndedCopy])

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
      message.success(color ? t('settings.avatarColorSaved') : t('settings.avatarColorReset'))
    } catch {
      message.error(t('settings.failedToSaveColor'))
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
        message.info(t('settings.nothingToSave'))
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
        newAddress
          ? t('settings.profileUpdatedCheckEmail', { email: newAddress })
          : t('settings.profileUpdated'),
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
        profileForm.setFields([{ name: field, errors: [errorMessage(code, language)] }])
      } else {
        message.error(errorMessage(code, language))
      }
    }
  }

  const confirmRevoke = (token: ApiTokenListItem) => {
    modal.confirm({
      title: t('settings.revokeTitle', { name: token.name }),
      content: t('settings.revokeDesc'),
      okText: t('settings.revoke'),
      okButtonProps: { danger: true },
      onOk: async () => {
        await revoke(token.id).unwrap()
        message.success(t('settings.tokenRevokedToast'))
      },
    })
  }

  const tokenColumns: TableColumnsType<ApiTokenListItem> = [
    { title: t('settings.tokenName'), dataIndex: 'name', render: (n) => <Text strong>{n}</Text> },
    {
      title: t('settings.tokenStatus'),
      render: (_, token) =>
        token.revoked_at
          ? <Tag>{t('settings.tokenRevoked')}</Tag>
          : <Tag color="success">{t('settings.tokenActive')}</Tag>,
      width: 120,
    },
    {
      title: t('settings.tokenCreated'),
      dataIndex: 'created_at',
      render: (d: string) => new Date(d).toLocaleString(),
      width: 180,
    },
    {
      title: t('settings.tokenLastUsed'),
      dataIndex: 'last_used_at',
      render: (d: string | null) => (d ? new Date(d).toLocaleString() : '—'),
      width: 180,
    },
    {
      title: '',
      render: (_, token) => (
        token.revoked_at
          ? <Text type="secondary">—</Text>
          : <Button danger size="small" icon={<DeleteOutlined />} onClick={() => confirmRevoke(token)}>
              {t('settings.revoke')}
            </Button>
      ),
      width: 120,
    },
  ]

  // Default-size cards: 24px body padding, per the UI-SPEC spacing table (the small card's 12px is
  // the token D25 dropped).
  return (
    <Space orientation="vertical" size={16} style={{ width: '100%' }}>
      <Title level={3} style={{ marginBottom: 0 }}>{t('settings.title')}</Title>

      <Card title={t('settings.appearance')}>
        <Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>
          {t('settings.appearanceDesc')}
        </Text>
        <ThemeSwitcher />
      </Card>

      <Card title={t('settings.avatarColor')}>
        <Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>
          {t('settings.avatarColorDesc')}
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
              {t('settings.save')}
            </Button>
            <Button
              disabled={!me.avatar_color && !pendingColor}
              onClick={() => saveAvatarColor(null)}
            >
              {t('settings.resetToAuto')}
            </Button>
          </Space>
        )}
      </Card>

      <Card title={t('settings.profile')}>
        {me && (
          <Space size={8} align="center" wrap style={{ marginBottom: 16 }}>
            <Text strong>{t('settings.role')}</Text>
            <RoleTag isLead={isLeadUser(me)} subLead={isSubLead(me)} />
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              {t('settings.rolesManagedByLead')}
            </Text>
          </Space>
        )}
        {/* name="profile": field ids get a prefix, so this form's Current password never shares an
            id with the Change password card's. */}
        <Form form={profileForm} name="profile" layout="vertical" style={{ maxWidth: 480 }}>
          <Form.Item
            label={t('profile.username')}
            name="username"
            extra={t('profile.usernameExtra')}
            rules={[
              { required: true, whitespace: true, message: t('profile.usernameRequired') },
              {
                validator: (_, value: string | undefined) => {
                  const trimmed = (value ?? '').trim()
                  if (!trimmed || trimmed === me?.username || USERNAME_RE.test(trimmed)) {
                    return Promise.resolve()
                  }
                  return Promise.reject(new Error(t('profile.usernameInvalid')))
                },
              },
            ]}
          >
            <Input autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
          </Form.Item>
          <Form.Item
            label={t('profile.displayName')}
            name="name"
            rules={[
              { required: true, whitespace: true, message: t('profile.displayNameRequired') },
              { max: 200, message: t('profile.displayNameMax') },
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
            {t('profile.saveProfile')}
          </Button>
        </Form>
      </Card>

      {/* id="telegram": the /settings#telegram target (T3), next to the Telegram handle above. */}
      <Card
        id="telegram"
        ref={telegramCardRef}
        title={t('settings.telegram')}
        style={{ scrollMarginTop: HEADER_HEIGHT + token.margin }}
      >
        <ConnectTelegram />
      </Card>

      {/* id="meetings": the /settings#meetings target (D-17, D-23, D-26, U33): the reminder
          switches, then the calendar subscription. */}
      <Card
        id="meetings"
        ref={meetingsCardRef}
        title={t('settings.meetings')}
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
        title={t('settings.changePassword')}
        style={{ scrollMarginTop: HEADER_HEIGHT + token.margin }}
      >
        <Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>
          {t('settings.changePasswordDesc')}
        </Text>
        {link && (
          <Alert
            type="info"
            style={{ marginBottom: 16, maxWidth: 480 }}
            title={t('settings.signedInWithEmailLink', { until: formatTimestamp(link.until.toISOString(), undefined, undefined, language) })}
          />
        )}
        {me && (
          <ChangePasswordForm
            mode="settings"
            username={me.username}
            currentOptional={link != null}
            newPasswordRef={newPasswordRef}
            onSuccess={() => message.success(t('settings.passwordChanged'))}
          />
        )}
      </Card>

      <Card
        title={t('settings.apiTokens')}
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setIssueOpen(true)}>
            {t('settings.issueToken')}
          </Button>
        }
      >
        <Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>
          {t('settings.apiTokensDesc')}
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
