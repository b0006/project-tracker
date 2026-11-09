import { Grid } from 'antd'

/** Card body padding: 16 below md, AntD's default 24 from md (the RoadmapOverview rule). */
export const useCardBody = () => {
  const screens = Grid.useBreakpoint()
  return screens.md ? undefined : { body: { padding: 16 } }
}
