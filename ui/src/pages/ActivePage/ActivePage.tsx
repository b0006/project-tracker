import { useLanguageContext } from '@/shared/lib/language'
import { TicketListView } from '@/widgets/TicketListView'

export const ActivePage = () => {
  const { t } = useLanguageContext()
  return <TicketListView title={t('nav.active')} view="active" />
}
