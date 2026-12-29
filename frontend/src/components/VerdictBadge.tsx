import { AlertTriangle, Bot, CheckCircle2, HelpCircle, Sparkles } from 'lucide-react';
import type { VerdictType } from '../lib/schemas';

const VERDICT_META: Record<
  VerdictType,
  { label: string; tone: string; Icon: typeof AlertTriangle }
> = {
  could_not_verify: {
    label: 'Could not verify',
    tone: 'badge-warning',
    Icon: AlertTriangle,
  },
  ai_generated: {
    label: 'AI generated',
    tone: 'badge-danger',
    Icon: Bot,
  },
  ai_edited: {
    label: 'AI edited',
    tone: 'badge-warning',
    Icon: Sparkles,
  },
  likely_ai_generated: {
    label: 'Likely AI generated (visible watermark)',
    tone: 'badge-warning',
    Icon: HelpCircle,
  },
  no_markers_found: {
    label: 'No AI markers found',
    tone: 'badge-success',
    Icon: CheckCircle2,
  },
};

export function VerdictBadge({ verdict }: { verdict: VerdictType }) {
  const { label, tone, Icon } = VERDICT_META[verdict];
  return (
    <span className={`badge ${tone}`}>
      <Icon size={14} aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
