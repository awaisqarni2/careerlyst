import React, {createContext, useContext, useEffect, useMemo, useState} from 'react';
import {Moon, Sun} from 'lucide-react';

const STORAGE_KEY = 'carrerlyst-theme';
const VALID_MODES = new Set(['light', 'dark']);

const ThemeContext = createContext({
  mode: 'light',
  resolved: 'light',
  setMode: () => {},
  toggle: () => {},
});

function getInitialMode() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved && VALID_MODES.has(saved)) return saved;
  } catch {
    // Ignore storage access errors in restricted environments.
  }
  return 'light';
}

function applyThemeToDocument(resolved) {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;
  root.dataset.theme = resolved;
  root.style.colorScheme = resolved;
  root.classList.toggle('dark', resolved === 'dark');
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) {
    meta.setAttribute('content', resolved === 'dark' ? '#141415' : '#f7f6f2');
  }
}

export function ThemeProvider({children}) {
  const [mode, setModeState] = useState(getInitialMode);

  useEffect(() => {
    applyThemeToDocument(mode);
  }, [mode]);

  const setMode = next => {
    const normalized = VALID_MODES.has(next) ? next : 'light';
    applyThemeToDocument(normalized);
    setModeState(normalized);
    try {
      localStorage.setItem(STORAGE_KEY, normalized);
    } catch {
      // Ignore storage access errors.
    }
  };

  const toggle = () => {
    setMode(mode === 'dark' ? 'light' : 'dark');
  };

  const value = useMemo(
    () => ({mode, resolved: mode, setMode, toggle}),
    [mode],
  );

  return (
    <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}

const OPTIONS = [
  ['light', 'Light', Sun],
  ['dark', 'Dark', Moon],
];

export function ThemeSwitcher() {
  const {mode, setMode} = useTheme();
  return (
    <div className="theme-switcher" role="group" aria-label="Color theme">
      {OPTIONS.map(([key, label, Icon]) => {
        const active = mode === key;
        return (
          <button
            key={key}
            type="button"
            className={'theme-opt ' + (active ? 'active' : '')}
            aria-pressed={active}
            title={`Use ${label.toLowerCase()} theme`}
            onClick={() => setMode(key)}
          >
            <Icon size={16} strokeWidth={1.5} />
            <span>{label}</span>
          </button>
        );
      })}
    </div>
  );
}

export function ThemeToggleButton({className = ''}) {
  const {resolved, toggle} = useTheme();
  const isDark = resolved === 'dark';
  return (
    <button
      type="button"
      className={'icon-btn theme-toggle-btn ' + className}
      aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      onClick={toggle}
    >
      {isDark ? <Sun size={16} strokeWidth={1.5} /> : <Moon size={16} strokeWidth={1.5} />}
    </button>
  );
}
