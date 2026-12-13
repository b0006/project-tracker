import { Button, Modal } from 'antd'
import { useLanguageContext } from '@/shared/lib/language'
import { OneTimeSecret } from '@/shared/ui/OneTimeSecret'

// The reveal's data. Component state only: never Redux, the RTK cache, the URL or storage.
export interface SignInLink {
  name: string
  url: string
}

interface Props {
  open: boolean
  link: SignInLink | null
  /** The only exit: "I've copied the link". */
  onDone: () => void
  /** Runs after the close animation; the owner drops the URL here. */
  afterClose: () => void
}

/**
 * The lead's one-time sign-in link for a teammate (UI-SPEC "Copy sign-in link", D-11, U17, U23).
 * The server stores only the hash, so the URL is shown once: no close icon, no mask or Esc close,
 * and the only exit is **I've copied the link**. The owner keeps the URL in component state and
 * drops it on `afterClose`.
 */
export const SignInLinkReveal = ({ open, link, onDone, afterClose }: Props) => {
  const { t } = useLanguageContext()
  return (
    <Modal
      open={open}
      title={link ? t('users.signInLinkTitle', { name: link.name }) : undefined}
      closable={false}
      mask={{ closable: false }}
      keyboard={false}
      destroyOnHidden
      afterClose={afterClose}
      footer={
        <Button type="primary" onClick={onDone}>
          {t('users.copiedLink')}
        </Button>
      }
    >
      {link && (
        <OneTimeSecret
          value={link.url}
          label={t('users.signInLinkLabel')}
          warningTitle={t('users.copyLinkNow')}
          warningBody={t('users.signInLinkBody', { name: link.name })}
          copyLabel={t('users.copyLink')}
          copiedMessage={t('users.signInLinkCopied')}
          copyFailedMessage={t('users.copyLinkFailed')}
        />
      )}
    </Modal>
  )
}
