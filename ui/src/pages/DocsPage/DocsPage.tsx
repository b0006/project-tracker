import { Flex, Typography } from 'antd'
import { Link, useParams } from 'react-router-dom'
import { useListDocTreeQuery } from '@/entities/Doc'
import { DocView } from '@/widgets/DocView'
import { getRouteDoc } from '@/shared/const/router'

const { Title, Paragraph } = Typography

/** `/docs`: every page the caller can see, as links ordered by path (05-05 groups them). */
const DocsLanding = () => {
  const { data } = useListDocTreeQuery(undefined, {
    refetchOnFocus: true,
    refetchOnMountOrArgChange: true,
  })
  // Code-point order, the same as the server's ORDER BY path.
  const pages = [...(data?.pages ?? [])].sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0))
  return (
    <div style={{ maxWidth: 760 }}>
      <Title level={3}>Docs</Title>
      <Paragraph type="secondary">
        The team's conventions, the tracker's architecture and ADRs, and the product's
        architecture. Pages marked Maintained in the repo change through pull requests.
      </Paragraph>
      <Flex vertical gap={4}>
        {pages.map((page) => (
          <Link key={page.path} to={getRouteDoc(page.path)}>
            {page.title}
          </Link>
        ))}
      </Flex>
    </div>
  )
}

/**
 * The Docs space (D-16, UI-SPEC Interaction Contract 1), the app's first lazy page: `/docs` is
 * the landing, `/docs/<path>` a page. The splat is the doc path, without a trailing slash.
 */
export const DocsPage = () => {
  const splat = (useParams()['*'] ?? '').replace(/\/+$/, '')
  if (!splat) return <DocsLanding />
  return <DocView path={splat} />
}
