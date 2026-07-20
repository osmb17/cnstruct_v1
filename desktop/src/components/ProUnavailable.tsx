import { PRO_BASE, proMixedContentBlocked } from '../proApi'

// Shown when a Pro-backed admin panel (Weekly Feedback Review, Bug List) can't
// reach the CnstructPRO service. That backend is separate from the main app API
// (it lives in the VistaProgram repo) and often just isn't running; in the
// hosted https app the browser also blocks calls to an http://127.0.0.1 backend.
// This explains both, instead of leaving a bare "Load failed" and misleading
// (0) counts that read as "no data".
export default function ProUnavailable({ title }: { title: string }) {
  return (
    <div className="alert error">
      <p style={{ margin: '0 0 6px' }}>
        <b>{title} can't load.</b> The CnstructPRO backend at <code>{PRO_BASE}</code> isn't
        reachable, so no edits can be shown (the counts above are not real zeros).
      </p>
      <p className="dim" style={{ margin: '0 0 6px' }}>
        It's a separate service (the VistaProgram repo), not the main app API. Run it
        locally with <code>python3 -m src.cli api</code> (defaults to 127.0.0.1:8081), or
        set <code>VITE_PRO_API_BASE</code> to a hosted URL for the deployed app.
      </p>
      {proMixedContentBlocked() && (
        <p className="dim" style={{ margin: 0 }}>
          This page is served over https, so the browser refuses to call the http backend
          even when it's running. Use Chrome for local testing, or point{' '}
          <code>VITE_PRO_API_BASE</code> at an https URL.
        </p>
      )}
    </div>
  )
}
