import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from '@/app/App';
import { envResult } from '@/config/env';
import '@/styles/index.css';

const root = createRoot(document.getElementById('root')!);

root.render(
  <StrictMode>
    {envResult.ok ? (
      <App />
    ) : (
      <main className="p-6">
        <h1 className="text-lg font-semibold">Configuration error</h1>
        <p>{envResult.problem}</p>
      </main>
    )}
  </StrictMode>,
);
