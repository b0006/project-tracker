import { useLanguageContext } from '@/shared/lib/language'
import { TicketListView } from '@/widgets/TicketListView'

export const ArchivePage = () => {
  const { t } = useLanguageContext()
  return <TicketListView title={t('nav.archive')} view="archive" allowStatusFilter={false} />
}
