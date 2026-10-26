/**
 * One shared 1 s ticker for every running-session view (page, banner, dialogs). Components read
 * `now` through useSyncExternalStore so render stays pure; the interval only runs while someone
 * is subscribed.
 */
import { useSyncExternalStore } from 'react'

const TICK_MS = 1000

let now = Date.now()
let timer: ReturnType<typeof setInterval> | null = null
const listeners = new Set<() => void>()

function tick() {
  now = Date.now()
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  if (timer === null) {
    now = Date.now()
    timer = setInterval(tick, TICK_MS)
  }
  return () => {
    listeners.delete(listener)
    if (listeners.size === 0 && timer !== null) {
      clearInterval(timer)
      timer = null
    }
  }
}

function subscribeNothing(): () => void {
  return () => undefined
}

function getNow(): number {
  return now
}

/** Current time (ms epoch), re-rendering once a second while `enabled`. */
export function useNow(enabled = true): number {
  return useSyncExternalStore(enabled ? subscribe : subscribeNothing, getNow)
}
