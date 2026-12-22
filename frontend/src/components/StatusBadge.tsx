import {
  CircleAlert,
  CircleCheck,
  CircleX,
  LoaderCircle,
  type LucideIcon,
  Stamp,
} from 'lucide-react'
import { STATUS_LABELS } from '../lib/format'
import type { DocumentStatus } from '../types/api'

const STYLES: Record<DocumentStatus, { icon: LucideIcon; className: string }> = {
  processing: { icon: LoaderCircle, className: 'bg-accent-soft text-accent' },
  needs_review: { icon: CircleAlert, className: 'bg-warn-soft text-warn' },
  auto_approved: { icon: CircleCheck, className: 'bg-ok-soft text-ok' },
  verified: { icon: Stamp, className: 'bg-ok-soft text-ok' },
  failed: { icon: CircleX, className: 'bg-bad-soft text-bad' },
}

export function StatusBadge({ status }: { status: DocumentStatus }) {
  const { icon: Icon, className } = STYLES[status]
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-sm px-2 py-0.5 text-xs font-medium whitespace-nowrap ${className}`}
    >
      <Icon className={`size-3.5 ${status === 'processing' ? 'animate-spin' : ''}`} aria-hidden />
      {STATUS_LABELS[status]}
    </span>
  )
}
