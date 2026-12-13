import { useCallback, useState, type ReactNode } from 'react'
import { Alert, App, Button, Flex, Grid, Popconfirm, Space, Typography, theme } from 'antd'
import { CheckCircleOutlined, DisconnectOutlined, SendOutlined } from '@ant-design/icons'
import { useDeleteTeamChatMutation, type TeamChat } from '@/entities/Telegram'
import { errorMessage, getErrorCode } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { useLanguageContext } from '@/shared/lib/language'
import { ConnectTeamChatModal, type ConnectTeamChatMode } from './ConnectTeamChatModal'

const { Text } = Typography

/**
 * The page's `GET /telegram/team-chat` result (`useGetTeamChatQuery`): the page reads the team
 * chat once and passes it to every feature that needs it (UI-SPEC Contract 4).
 */
export interface TeamChatQuery {
  data?: TeamChat
  isError: boolean
  isFetching?: boolean
  refetch: () => unknown
}

interface ModalState {
  open: boolean
  mode: ConnectTeamChatMode
  boundBefore: string | null
  /** When this opening started (browser clock): the modal trusts only a `me` fetched since. */
  openedAt: number
}

const LINK_STYLE = { paddingInline: 0, height: 'auto' } as const

/**
 * The Team chat line, first in the Team report's Channel text card (D-19, D-26, D-30, UI-SPEC
 * "Team chat line"): off, not connected, connected (Change, Disconnect) or broken. It never
 * blocks the card: nothing while the status loads, a Reload line when it fails.
 */
export const TeamChatLine = ({ teamChat }: { teamChat: TeamChatQuery }) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  // Below `sm` the text comes first and the actions get their own line (UI-SPEC Responsive).
  const phone = !screens.sm
  const row = {
    vertical: phone,
    wrap: !phone,
    align: phone ? 'flex-start' : 'center',
    gap: phone ? 4 : 8,
  } as const
  const [modal, setModal] = useState<ModalState>({
    open: false,
    mode: 'connect',
    boundBefore: null,
    openedAt: 0,
  })
  const [deleteTeamChat] = useDeleteTeamChatMutation()
  const { data: chat, isError, isFetching, refetch } = teamChat

  const openModal = (mode: ConnectTeamChatMode) =>
    setModal({
      open: true,
      mode,
      boundBefore: chat?.bound ? chat.bound_at : null,
      openedAt: Date.now(),
    })
  const closeModal = useCallback(() => setModal((m) => ({ ...m, open: false })), [])

  // The Popconfirm's OK stays loading until this settles; the line refetches through the tag.
  const disconnect = async () => {
    try {
      await deleteTeamChat().unwrap()
      message.success(t('teamChat.disconnected'))
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e), language))
    }
  }

  let line: ReactNode
  if (!chat) {
    if (!isError) return null
    line = (
      <Text type="secondary">
        {t('teamChat.loadError')}{' '}
        <Button type="link" loading={isFetching} style={LINK_STYLE} onClick={() => void refetch()}>
          {t('teamChat.reload')}
        </Button>
      </Text>
    )
  } else if (!chat.enabled) {
    // D-26: no bot token on the server, so the report can only be copied.
    line = (
      <Space size={8} align="start">
        <SendOutlined aria-hidden style={{ color: token.colorTextSecondary }} />
        <Text type="secondary">{t('teamChat.notSetUp')}</Text>
      </Space>
    )
  } else if (chat.bound && chat.broken) {
    // D-19: the binding is kept, so the lead sees which chat stopped working.
    line = (
      <Alert
        type="warning"
        showIcon
        title={
          <span style={{ overflowWrap: 'anywhere' }}>
            {t('teamChat.brokenTitle', { title: chat.chat_title ?? t('teamChat.theTeamChat') })}
          </span>
        }
        description={t('teamChat.brokenDesc')}
        action={
          <Button size="small" onClick={() => openModal('connect')}>
            {t('teamChat.connectTeamChat')}
          </Button>
        }
      />
    )
  } else if (chat.bound) {
    const title = chat.chat_title
    line = (
      <Flex vertical gap={4}>
        <Flex {...row}>
          <Space size={8} align="start">
            <CheckCircleOutlined aria-hidden style={{ color: token.colorSuccess }} />
            <Text style={{ overflowWrap: 'anywhere' }}>
              {t('teamChat.lineLabel')}{' '}
              {title ? (
                <Text strong style={{ overflowWrap: 'anywhere' }}>{title}</Text>
              ) : (
                t('teamChat.connectedShort')
              )}
              {chat.thread && t('teamChat.inATopic')}
            </Text>
          </Space>
          <Flex wrap gap={8}>
            <Button type="link" style={LINK_STYLE} onClick={() => openModal('change')}>
              {t('teamChat.change')}
            </Button>
            <Popconfirm
              trigger="click"
              title={t('teamChat.disconnectTitle')}
              description={
                <span style={{ overflowWrap: 'anywhere' }}>
                  {t('teamChat.disconnectDesc', { title: title ?? t('teamChat.theTeamChat') })}
                </span>
              }
              okText={t('teamChat.disconnect')}
              cancelText={t('teamChat.keepIt')}
              okButtonProps={{ danger: true }}
              onConfirm={disconnect}
            >
              <Button type="link" danger icon={<DisconnectOutlined />} style={LINK_STYLE}>
                {t('teamChat.disconnect')}
              </Button>
            </Popconfirm>
          </Flex>
        </Flex>
        {chat.bound_at && (
          <Text type="secondary" style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
            {chat.bound_by
              ? t('teamChat.connectedBy', {
                  name: chat.bound_by,
                  when: formatTimestamp(chat.bound_at, undefined, undefined, language),
                })
              : t('teamChat.connectedOn', { when: formatTimestamp(chat.bound_at, undefined, undefined, language) })}
          </Text>
        )}
      </Flex>
    )
  } else {
    line = (
      <Flex {...row}>
        <Space size={8} align="start">
          <SendOutlined aria-hidden style={{ color: token.colorTextSecondary }} />
          <Text>{t('teamChat.notConnected')}</Text>
        </Space>
        <Button type="link" style={LINK_STYLE} onClick={() => openModal('connect')}>
          {t('teamChat.connectTeamChat')}
        </Button>
      </Flex>
    )
  }

  return (
    <>
      {line}
      <ConnectTeamChatModal
        open={modal.open}
        mode={modal.mode}
        boundBefore={modal.boundBefore}
        openedAt={modal.openedAt}
        chatConnected={!!chat?.bound && !chat.broken}
        onClose={closeModal}
      />
    </>
  )
}
