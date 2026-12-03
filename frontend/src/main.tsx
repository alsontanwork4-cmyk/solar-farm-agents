import { createRoot } from 'react-dom/client';
import '@fontsource-variable/inter';
import '@fontsource/doto/600.css';
import { App } from './App';
import { handOff, signInReturn } from './supabaseSignIn';
import './theme.css';
import './styles.css';
import './workspace.css';
import './dashboard.css';

const root = createRoot(document.getElementById('root')!);
const returned = signInReturn();

if (returned) {
  // A Supabase sign-in window came back. Hand the result to the tab that opened it and close.
  void handOff(returned).then((taken) => {
    if (!taken) { root.render(<App />); return; }
    window.close();
    root.render(<main className="sign-in-closed" role="status">
      {returned.outcome === 'signed_in' ? 'Signed in to Supabase.' : 'Supabase sign-in did not finish.'} You can close this window.
    </main>);
  });
} else {
  root.render(<App />);
}
