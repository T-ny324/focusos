import { ApiError } from '@/lib/api'

/** Readable text for an ApiError (string detail, or FastAPI's 422 list). */
export function errorText(err: unknown): string {
  if (err instanceof ApiError) {
    const d = err.detail
    if (typeof d === 'string') return d
    if (Array.isArray(d)) {
      return d
        .map((e: unknown) => {
          if (typeof e === 'object' && e !== null && 'msg' in e) {
            const { msg, loc } = e as { msg: unknown; loc?: unknown }
            const where = Array.isArray(loc) ? loc.filter((l) => l !== 'body').join('.') : ''
            return where ? `${where}: ${String(msg)}` : String(msg)
          }
          return String(e)
        })
        .join('; ')
    }
    return `Request failed (${err.status})`
  }
  return err instanceof Error ? err.message : 'Request failed'
}
