import { usePlannerHotkey } from './hotkeys'
import { useStartNext } from './useStartNext'

/** Global `s` → start the next planned block. Renders nothing; mount once in app/GlobalActions. */
export function StartNextBlockHotkey() {
  const { trigger } = useStartNext()
  usePlannerHotkey('s', trigger, 'Start next block')
  return null
}
