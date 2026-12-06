import { useEffect, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { AlertCircle, Check, Copy, Loader2, X } from 'lucide-react'

export function PageHeader({
  title,
  subtitle,
  actions,
  eyebrow,
}: {
  title: string
  subtitle?: string
  actions?: ReactNode
  eyebrow?: string
}) {
  return (
    <div className="mb-6 flex flex-col gap-4 border-b border-white/[0.06] pb-5 md:flex-row md:items-end md:justify-between">
      <div className="min-w-0">
        {eyebrow && (
          <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
            {eyebrow}
          </div>
        )}
        <h1 className="text-[22px] font-semibold leading-tight tracking-[-0.01em] text-slate-50">{title}</h1>
        {subtitle && <p className="mt-1.5 max-w-2xl text-[13px] leading-relaxed text-slate-400">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'ghost' | 'danger'
  loading?: boolean
  icon?: ReactNode
}

export function Button({ variant = 'ghost', loading, icon, children, className = '', ...rest }: ButtonProps) {
  const styles =
    variant === 'primary' ? 'btn-primary' : variant === 'danger' ? 'btn-danger' : 'btn-ghost'
  return (
    <button className={`${styles} ${className}`} disabled={rest.disabled || loading} {...rest}>
      {loading ? <Loader2 size={15} className="animate-spin" /> : icon}
      {children}
    </button>
  )
}

export function Card({
  children,
  className = '',
  padded = true,
}: {
  children: ReactNode
  className?: string
  padded?: boolean
}) {
  return <div className={`card ${padded ? 'card-pad' : ''} ${className}`}>{children}</div>
}

export function SectionTitle({
  title,
  hint,
  right,
}: {
  title: string
  hint?: string
  right?: ReactNode
}) {
  return (
    <div className="mb-4 flex items-start justify-between gap-3">
      <div>
        <h2 className="text-[12px] font-semibold uppercase tracking-[0.14em] text-slate-400">{title}</h2>
        {hint && <p className="mt-1 text-[12px] text-slate-500">{hint}</p>}
      </div>
      {right}
    </div>
  )
}

export function Field({
  label,
  hint,
  children,
  className = '',
}: {
  label: string
  hint?: string
  children: ReactNode
  className?: string
}) {
  return (
    <div className={className}>
      <label className="label">{label}</label>
      {children}
      {hint && <p className="mt-1.5 text-[11px] leading-relaxed text-slate-500">{hint}</p>}
    </div>
  )
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`input ${props.className || ''}`} />
}

export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`input leading-relaxed ${props.className || ''}`} />
}

export function Select({
  options,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement> & {
  options: { value: string | number; label: string }[]
}) {
  return (
    <select {...props} className={`input ${props.className || ''}`}>
      {options.map((option) => (
        <option key={option.value} value={option.value} className="bg-ink-850">
          {option.label}
        </option>
      ))}
    </select>
  )
}

export function Badge({
  children,
  tone = 'neutral',
}: {
  children: ReactNode
  tone?: 'neutral' | 'good' | 'warn' | 'bad' | 'gold' | 'info'
}) {
  const tones: Record<string, string> = {
    neutral: 'border-white/10 bg-white/[0.03] text-slate-400',
    good: 'border-emerald-500/25 bg-emerald-500/[0.08] text-emerald-300',
    warn: 'border-amber-500/25 bg-amber-500/[0.08] text-amber-300',
    bad: 'border-red-500/25 bg-red-500/[0.08] text-red-300',
    gold: 'border-gold-400/30 bg-gold-400/[0.08] text-gold-300',
    info: 'border-sky-500/20 bg-sky-500/[0.06] text-sky-300',
  }
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium ${tones[tone]}`}
    >
      {children}
    </span>
  )
}

export function StatusBadge({ status }: { status?: string }) {
  const value = (status || 'draft').toLowerCase()
  const map: Record<string, { tone: 'neutral' | 'good' | 'warn' | 'bad' | 'gold' | 'info'; label: string }> = {
    draft: { tone: 'neutral', label: 'Draft' },
    researched: { tone: 'info', label: 'Researched' },
    scripted: { tone: 'info', label: 'Script ready' },
    scenes_ready: { tone: 'info', label: 'Scenes ready' },
    narrated: { tone: 'warn', label: 'Narrated' },
    visuals_ready: { tone: 'warn', label: 'Visuals ready' },
    subtitled: { tone: 'warn', label: 'Subtitled' },
    rendering: { tone: 'gold', label: 'Rendering' },
    rendered: { tone: 'good', label: 'Rendered' },
    published: { tone: 'good', label: 'Published' },
    failed: { tone: 'bad', label: 'Failed' },
    completed: { tone: 'good', label: 'Completed' },
    running: { tone: 'gold', label: 'Running' },
    queued: { tone: 'neutral', label: 'Queued' },
  }
  const entry = map[value] || { tone: 'neutral' as const, label: status || 'Unknown' }
  return <Badge tone={entry.tone}>{entry.label}</Badge>
}

export function Progress({ value, className = '' }: { value: number; className?: string }) {
  return (
    <div
      className={`h-1.5 w-full overflow-hidden rounded-full bg-white/[0.07] ${className}`}
      role="progressbar"
      aria-valuenow={Math.round(Math.max(0, Math.min(100, value)))}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className="h-full rounded-full bg-gold-400 transition-all duration-300"
        style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
      />
    </div>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-[13px] text-slate-400">
      <Loader2 size={15} className="animate-spin" />
      {label || 'Working…'}
    </div>
  )
}

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string
  description?: string
  action?: ReactNode
  icon?: ReactNode
}) {
  return (
    <div className="flex flex-col items-start gap-4 rounded-lg border border-dashed border-white/[0.09] bg-white/[0.012] px-6 py-10 sm:flex-row sm:items-center">
      {icon && (
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-white/[0.08] bg-ink-900 text-slate-500">
          {icon}
        </div>
      )}
      <div className="min-w-0 flex-1">
        <h3 className="text-[14px] font-medium text-slate-200">{title}</h3>
        {description && <p className="mt-1 max-w-xl text-[13px] leading-relaxed text-slate-500">{description}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

export function Toggle({
  checked,
  onChange,
  label,
  hint,
}: {
  checked: boolean
  onChange: (value: boolean) => void
  label: string
  hint?: string
}) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4 rounded-md border border-white/[0.06] bg-white/[0.015] px-4 py-3">
      <span>
        <span className="block text-[13px] font-medium text-slate-200">{label}</span>
        {hint && <span className="mt-0.5 block text-[11px] leading-relaxed text-slate-500">{hint}</span>}
      </span>
      <span
        role="switch"
        aria-checked={checked}
        aria-label={label}
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault()
            onChange(!checked)
          }
        }}
        onClick={() => onChange(!checked)}
        className={`relative mt-0.5 h-5 w-9 shrink-0 rounded-full transition ${
          checked ? 'bg-gold-400' : 'bg-white/15'
        }`}
      >
        <span
          className={`absolute top-0.5 h-4 w-4 rounded-full bg-ink-950 transition-all ${
            checked ? 'left-[18px]' : 'left-0.5'
          }`}
        />
      </span>
    </label>
  )
}

export function Modal({
  open,
  onClose,
  title,
  children,
  footer,
}: {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
  footer?: ReactNode
}) {
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [onClose])

  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div className="w-full max-w-lg animate-fade-up rounded-lg border border-white/10 bg-ink-850 p-6 shadow-overlay">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-[16px] font-semibold text-slate-50">{title}</h3>
          <button
            onClick={onClose}
            className="rounded-md p-1.5 text-slate-400 hover:bg-white/5 hover:text-white"
            aria-label="Close"
          >
            <X size={17} />
          </button>
        </div>
        <div className="text-[13px] text-slate-300">{children}</div>
        {footer && <div className="mt-6 flex justify-end gap-2">{footer}</div>}
      </div>
    </div>
  )
}

export function CopyButton({ value, label = 'Copy' }: { value: string; label?: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value)
          setCopied(true)
          window.setTimeout(() => setCopied(false), 1800)
        } catch {
          /* clipboard blocked */
        }
      }}
      className="inline-flex items-center gap-1.5 rounded border border-white/10 px-2 py-1 text-[11px] text-slate-400 hover:border-white/20 hover:text-white"
    >
      {copied ? <Check size={12} /> : <Copy size={12} />}
      {copied ? 'Copied' : label}
    </button>
  )
}

export function StatCard({
  label,
  value,
  hint,
  icon,
  accent = 'gold',
}: {
  label: string
  value: string | number
  hint?: string
  icon?: ReactNode
  accent?: 'gold' | 'violet' | 'mint' | 'sky' | 'rose'
}) {
  // The palette is deliberately restrained: the numeral carries the weight and
  // the accent only tints the icon, so six cards cannot compete with each other.
  const accents: Record<string, string> = {
    gold: 'text-gold-400',
    violet: 'text-slate-400',
    mint: 'text-emerald-400',
    sky: 'text-sky-400',
    rose: 'text-rose-400',
  }
  return (
    <div className="card p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="truncate text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">
          {label}
        </span>
        {icon && <span className={`shrink-0 ${accents[accent]}`}>{icon}</span>}
      </div>
      <div className="mono-num mt-2 text-[24px] font-semibold leading-none tracking-tight text-slate-50">
        {value}
      </div>
      {hint && <div className="mt-1.5 text-[11px] text-slate-500">{hint}</div>}
    </div>
  )
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-start gap-2 rounded-md border border-red-500/25 bg-red-500/[0.07] px-3.5 py-2.5 text-[12px] text-red-200">
      <AlertCircle size={14} className="mt-0.5 shrink-0" />
      <span className="leading-relaxed">{children}</span>
    </div>
  )
}
