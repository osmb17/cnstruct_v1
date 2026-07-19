import { useState } from 'react'
import { saveProfile, type Profile } from '../api'

interface Props {
  initial: Profile
  onSaved: (p: Profile) => void
  onClose: () => void
}

// The editable text fields, in display order. `detailer_name` is the person who
// used to be typed into the "Detailer" box; it now lives here and auto-fills the
// export title block.
const TEXT_FIELDS: { key: keyof Profile; label: string; placeholder: string; type?: string }[] = [
  { key: 'detailer_name', label: 'Your name', placeholder: 'e.g. D. Rios' },
  { key: 'detailer_title', label: 'Title', placeholder: 'Estimator / Detailer' },
  { key: 'business_name', label: 'Business name', placeholder: 'Vista Steel Company' },
  { key: 'address', label: 'Street address', placeholder: '1234 Rebar Way' },
  { key: 'city_state_zip', label: 'City, State ZIP', placeholder: 'Ventura, CA 93003' },
  { key: 'phone', label: 'Phone', placeholder: '805-653-1189' },
  { key: 'email', label: 'Email', placeholder: 'info@company.com', type: 'email' },
  { key: 'website', label: 'Website', placeholder: 'company.com' },
  { key: 'license_no', label: 'License #', placeholder: 'contractor / cert no.' },
]

// Read an image file and downscale it to a small PNG data URI. The logo box in
// the PDF is under an inch, so 360px wide is plenty and keeps the stored profile
// (and every API round-trip) light.
function readLogo(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('Could not read that file'))
    reader.onload = () => {
      const img = new Image()
      img.onerror = () => reject(new Error('That does not look like an image'))
      img.onload = () => {
        const maxW = 360
        const scale = Math.min(1, maxW / img.width)
        const w = Math.max(1, Math.round(img.width * scale))
        const h = Math.max(1, Math.round(img.height * scale))
        const canvas = document.createElement('canvas')
        canvas.width = w
        canvas.height = h
        const ctx = canvas.getContext('2d')
        if (!ctx) {
          resolve(reader.result as string)
          return
        }
        ctx.drawImage(img, 0, 0, w, h)
        resolve(canvas.toDataURL('image/png'))
      }
      img.src = reader.result as string
    }
    reader.readAsDataURL(file)
  })
}

export default function ProfilePanel({ initial, onSaved, onClose }: Props) {
  const [form, setForm] = useState<Profile>(initial)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const set = (key: keyof Profile, value: string) => setForm((f) => ({ ...f, [key]: value }))

  async function onLogo(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    e.target.value = '' // allow re-picking the same file
    if (!file) return
    setError(null)
    try {
      set('logo', await readLogo(file))
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function onSave() {
    setSaving(true)
    setError(null)
    try {
      const saved = await saveProfile(form)
      onSaved(saved)
      onClose()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="profile-overlay" onClick={onClose}>
      <div className="profile-modal" onClick={(e) => e.stopPropagation()}>
        <div className="profile-head">
          <h2>Business Profile</h2>
          <button className="profile-close" onClick={onClose} aria-label="Close">×</button>
        </div>
        <p className="profile-sub">
          Appears on your PDF exports: the logo and company block in the title
          block, and your name as the detailer.
        </p>

        <div className="profile-logo-row">
          <div className="profile-logo-box">
            {form.logo
              ? <img src={form.logo} alt="Logo preview" />
              : <span className="profile-logo-ph">No logo</span>}
          </div>
          <div className="profile-logo-actions">
            <label className="profile-upload">
              {form.logo ? 'Replace logo' : 'Upload logo'}
              <input type="file" accept="image/*" onChange={onLogo} />
            </label>
            {form.logo && (
              <button className="profile-logo-clear" onClick={() => set('logo', '')}>
                Remove
              </button>
            )}
            <span className="profile-hint">PNG or JPG. Scaled down automatically.</span>
          </div>
        </div>

        <div className="profile-grid">
          {TEXT_FIELDS.map((f) => (
            <label key={f.key} className="profile-field">
              <span>{f.label}</span>
              <input
                type={f.type ?? 'text'}
                value={form[f.key]}
                placeholder={f.placeholder}
                onChange={(e) => set(f.key, e.target.value)}
              />
            </label>
          ))}
        </div>

        {error && <div className="profile-error">{error}</div>}

        <div className="profile-actions">
          <button className="profile-cancel" onClick={onClose} disabled={saving}>Cancel</button>
          <button className="profile-save" onClick={onSave} disabled={saving}>
            {saving ? 'Saving…' : 'Save profile'}
          </button>
        </div>
      </div>
    </div>
  )
}
