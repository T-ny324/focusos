/** Theme switching: `.light` on <html> flips the design tokens in src/index.css; absent = dark. */
import type { Theme } from './types'

export interface ThemeRoot {
  classList: { toggle(token: string, force?: boolean): boolean }
}

const LIGHT_CLASS = 'light'

function documentRoot(): ThemeRoot | null {
  return typeof document === 'undefined' ? null : document.documentElement
}

export function isTheme(value: unknown): value is Theme {
  return value === 'dark' || value === 'light'
}

/** Apply a theme to the page immediately. Safe to call outside a browser (no-op). */
export function applyTheme(theme: Theme, root: ThemeRoot | null = documentRoot()): void {
  root?.classList.toggle(LIGHT_CLASS, theme === 'light')
}
