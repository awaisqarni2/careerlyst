import React from 'react';
import {createRoot} from 'react-dom/client';
import {Agentation} from 'agentation';
import './styles.css';
import {Theme} from '@astryxdesign/core/theme';
import {themes, defaultThemeSlug} from './astryx-themes';
import {ThemeProvider, useTheme} from './theme';
import App from './App';

function ThemedApp() {
  const {resolved} = useTheme();
  return (
    <Theme theme={themes[defaultThemeSlug]} mode={resolved}>
      <App />
      {import.meta.env.DEV && <Agentation endpoint="http://localhost:4747" />}
    </Theme>
  );
}

createRoot(document.getElementById('root')).render(
  <ThemeProvider>
    <ThemedApp />
  </ThemeProvider>,
);
