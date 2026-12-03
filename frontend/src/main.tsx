import { createRoot } from 'react-dom/client';
import '@fontsource-variable/inter';
import '@fontsource/doto/600.css';
import { App } from './App';
import './theme.css';
import './styles.css';
import './workspace.css';
import './dashboard.css';

createRoot(document.getElementById('root')!).render(<App />);
