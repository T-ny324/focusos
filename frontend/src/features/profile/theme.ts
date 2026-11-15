/** Chart colours: series colours are fixed per theme; the rest is read from the CSS tokens. */
import { useEffect, useState } from 'react'

export interface ThemeColors {
  light: boolean
  /** Series colours (validated for colour-vision deficiency and contrast). */
  current: string
  compared: string
  border: string
  muted: string
  fg: string
  panel: string
}

const SERIES = {
  dark: { current: '#5b8def', compared: '#c4860a' },
  light: { current: '#2f5fd0', compared: '#b45309' },
} as const

const FALLBACK = {
  dark: { border: '#262b33', muted: '#8b93a1', fg: '#e6e8eb', panel: '#13161b' },
  light: { border: '#dcdfe4', muted: '#5f6673', fg: '#15171a', panel: '#ffffff' },
} as const

export function readThemeColors(): ThemeColors {
  const root = document.documentElement
  const light = root.classList.contains('light')
  const mode = light ? 'light' : 'dark'
  const style = getComputedStyle(root)
  const token = (name: string, fallback: string) =>
    style.getPropertyValue(`--color-${name}`).trim() || fallback
  const fb = FALLBACK[mode]
  return {
    light,
    ...SERIES[mode],
    border: token('border', fb.border),
    muted: token('muted', fb.muted),
    fg: token('fg', fb.fg),
    panel: token('panel', fb.panel),
  }
}

/** Re-reads whenever the `class` attribute of <html> changes (theme switch). */
export function useThemeColors(): ThemeColors {
  const [colors, setColors] = useState<ThemeColors>(readThemeColors)
  useEffect(() => {
    const observer = new MutationObserver(() => setColors(readThemeColors()))
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
    return () => observer.disconnect()
  }, [])
  return colors
}
