import { useEffect, useState } from 'react'
import type { FormState } from '../types'
import { shareModel } from '../api'
import { IS_MOBILE } from '../lib/modelViewer'

// Device-aware "View in 3D" (Waldo, 2026-08-03): the in-app spinner is gone —
// anyone who wants desktop 3D downloads the CAD model. This mints the share
// immediately; a phone jumps straight to /ar/<token> (place on site at true
// size), a computer shows the QR to hand the link to the phone that's on site.

interface Props {
  template: string
  inputs: FormState
  onClose: () => void
}

export default function ArShare({ template, inputs, onClose }: Props) {
  const [qr, setQr] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const info = await shareModel(template, inputs)
        if (cancelled) return
        const arUrl = `${window.location.origin}/ar/${info.token}`
        if (IS_MOBILE) {
          // Already on the phone: no QR ceremony, straight to AR.
          window.location.assign(arUrl)
          return
        }
        const QRCode = await import('qrcode')
        const dataUrl = await QRCode.toDataURL(arUrl, { width: 240, margin: 1 })
        if (!cancelled) setQr(dataUrl)
      } catch (e) {
        if (!cancelled) setError((e as Error).message)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [template, inputs])

  return (
    <div className="history-overlay" onClick={onClose}>
      <div
        className="history-modal arshare-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="history-head">
          <h2>{template} — view on site</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>
        {error ? (
          <div className="alert warn">{error}</div>
        ) : IS_MOBILE ? (
          <div className="arshare-status">Opening AR…</div>
        ) : qr ? (
          <div className="arshare-body">
            <img
              className="arshare-qr"
              src={qr}
              alt="QR code opening this model in AR on a phone"
            />
            <p className="arshare-note">
              Scan with the phone that's on site — the structure places on
              the ground at its real size. The link keeps working for 7 days,
              so it can be texted to the crew ahead of time.
            </p>
          </div>
        ) : (
          <div className="arshare-status">Preparing model…</div>
        )}
      </div>
    </div>
  )
}
