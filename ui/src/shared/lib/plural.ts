/** `1 ticket`, `2 tickets`, `0 tickets`. English only (ADR 0009); pass `many` for irregular forms. */
export const plural = (n: number, one: string, many = `${one}s`): string =>
  `${n} ${n === 1 ? one : many}`
