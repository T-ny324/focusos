/**
 * App-wide hotkeys and overlays that must work on every page. Features export these components
 * from their index.ts; they are mounted exactly once here so they never double-register.
 *   d  log a distraction on the running session      (focus)
 *   q  quick-log a practice question                  (practice)
 *   s  start the next planned block / k skip it       (planner)
 */
import { DistractionHotkey } from '@/features/focus'
import { SkipBlockHotkey, StartNextBlockHotkey } from '@/features/planner'
import { QuickLogHotkey } from '@/features/practice'

export function GlobalActions() {
  return (
    <>
      <DistractionHotkey />
      <QuickLogHotkey />
      <StartNextBlockHotkey />
      <SkipBlockHotkey />
    </>
  )
}
