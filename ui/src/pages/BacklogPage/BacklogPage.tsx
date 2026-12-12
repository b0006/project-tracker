import { useLanguageContext } from '@/shared/lib/language'
import { TicketListView } from '@/widgets/TicketListView'

export const BacklogPage = () => {
  const { t } = useLanguageContext()
  return <TicketListView title={t('nav.backlog')} view="backlog" />
}
