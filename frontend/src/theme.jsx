import { createContext, useContext, useState } from 'react'

export const T_LIGHT = {
  base: '#F5F2EF', surface: '#FFFFFF', elevated: '#EDEAE7', border: '#DDD9D5',
  borderSubtle: '#E8E4E0', textPrimary: '#1A1614', textSecondary: '#6B6460',
  textMuted: '#A89E99', accent: '#C41400', accentHover: '#A81100',
  green: '#16A34A', amber: '#D97706', red: '#DC2626',
  greenDim: 'rgba(22,163,74,0.10)', amberDim: 'rgba(217,119,6,0.10)',
  redDim: 'rgba(220,38,38,0.10)', accentDim: 'rgba(196,20,0,0.08)',
}

export const T_DARK = {
  base: '#1C1F24', surface: '#23272E', elevated: '#2A2F38', border: '#383E48',
  borderSubtle: '#2E333B', textPrimary: '#D4DCE8', textSecondary: '#8892A0',
  textMuted: '#555E6B', accent: '#E03010', accentHover: '#F04020',
  green: '#22C55E', amber: '#F59E0B', red: '#EF4444',
  greenDim: 'rgba(34,197,94,0.12)', amberDim: 'rgba(245,158,11,0.12)',
  redDim: 'rgba(239,68,68,0.12)', accentDim: 'rgba(224,48,16,0.14)',
}

const ThemeCtx = createContext({ T: T_LIGHT, dark: false, setDark: () => {} })

export function ThemeProvider({ children }) {
  const [dark, setDark] = useState(false)
  return (
    <ThemeCtx.Provider value={{ T: dark ? T_DARK : T_LIGHT, dark, setDark }}>
      {children}
    </ThemeCtx.Provider>
  )
}

export function useTheme() {
  return useContext(ThemeCtx)
}
