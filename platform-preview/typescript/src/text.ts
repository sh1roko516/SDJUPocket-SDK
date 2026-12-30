/** These helpers also run in the isolated guest, without TextEncoder or Buffer. */
export const hidden = /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u

export function isLabel(value: unknown, max: number, optional = false): value is string {
  return typeof value === 'string' && (optional || value.length > 0) && value.length <= max &&
    value.trim() === value && !hidden.test(value)
}

export function utf8Size(value: string): number {
  let bytes = 0
  for (const char of value) {
    const code = char.codePointAt(0)!
    bytes += code < 128 ? 1 : code < 2048 ? 2 : code < 65536 ? 3 : 4
  }
  return bytes
}
