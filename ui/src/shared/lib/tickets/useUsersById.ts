import { useListUsersQuery } from '@/entities/User'

export function useUsersById() {
  const { data: users } = useListUsersQuery()
  const byId = new Map<number, { name: string; username: string; avatar_color?: string | null }>()
  for (const u of users ?? []) {
    byId.set(u.id, { name: u.name, username: u.username, avatar_color: u.avatar_color })
  }
  const nameOf = (id: number | null | undefined) =>
    id == null ? '—' : byId.get(id)?.name ?? `#${id}`
  const colorOf = (id: number | null | undefined): string | undefined =>
    id == null ? undefined : byId.get(id)?.avatar_color ?? undefined
  return { users: users ?? [], byId, nameOf, colorOf }
}
