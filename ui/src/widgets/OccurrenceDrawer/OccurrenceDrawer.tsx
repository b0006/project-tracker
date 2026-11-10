export interface OccurrenceKey {
  meetingId: number
  occurrenceDate: string
}

export interface OccurrenceDrawerProps {
  occ: OccurrenceKey | null
  open: boolean
  onClose: () => void
  isLead: boolean
  viewerZone: string
  now: number
  onEditSeries?: (meetingId: number) => void
}

// RED stub (07-17 Task 2): the Drawer arrives with the GREEN commit.
export const OccurrenceDrawer = (props: OccurrenceDrawerProps) => {
  void props
  return null
}
