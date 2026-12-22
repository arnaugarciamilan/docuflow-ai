import { useState } from 'react'

export type Theme = 'light' | 'dark'

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(() =>
    document.documentElement.classList.contains('dark') ? 'dark' : 'light',
  )

  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.classList.toggle('dark', next === 'dark')
    try {
      localStorage.setItem('docuflow-theme', next)
    } catch {
      // Sin almacenamiento, el tema dura hasta que se recarga la página.
    }
    setTheme(next)
  }

  return { theme, toggle }
}
