export function statusLabel(s?: string | null): string {
  if (s === 'ready') return '待开始'
  if (s === 'in_progress') return '进行中'
  if (s === 'paused') return '已暂停'
  if (s === 'submitted') return '已提交'
  return s || ''
}

export function questionSourceLabel(s?: string | null): string {
  if (s === 'llm_generated') return '大模型出题'
  if (s === 'mixed') return '混合出题'
  if (s === 'rule_generated') return '规则出题'
  if (s === 'demo') return '演示数据'
  return s || ''
}

export function evalStatusLabel(s?: string | null): string {
  if (s === 'pending' || s === 'rule_pending') return '待评价'
  if (s === 'rule_evaluated') return '规则评价'
  if (s === 'llm_evaluated') return '大模型评价'
  return s || ''
}

export function evaluationSourceLabel(
  provider?: string | null,
  model?: string | null,
  source?: string | null,
): string {
  const p = (provider || '').trim()
  const m = (model || '').trim()
  const src = (source || '').trim()

  if (p === 'dashscope' || src === 'llm') {
    const parts = [p, m].filter(Boolean).join(' / ')
    return parts ? `大模型评价（${parts}）` : '大模型评价'
  }
  if (p === 'rule-engine' || src === 'rule') {
    return m ? `规则引擎评价（${m}）` : '规则引擎评价'
  }
  if (p === 'demo' || src === 'demo') {
    return '演示数据评价'
  }

  const fallback = [p, m, src].filter(Boolean).join(' · ')
  return fallback || '来源未标注'
}

export function evaluationAlertText(
  evaluation: Record<string, unknown> | null | undefined,
): string {
  if (!evaluation) return '尚未生成评价，可在右上角点击「重新评价」。'
  const provider = String(evaluation.provider || '')
  const source = String(evaluation.source || '')
  if (provider === 'dashscope' || source === 'llm') {
    return '本评价由大模型生成，仅供练习参考，不代表真实面试官结论。'
  }
  if (provider === 'rule-engine' || source === 'rule') {
    return '本评价由规则引擎按关键词与结构评分，仅供参考。'
  }
  if (provider === 'demo' || source === 'demo') {
    return '本条为演示数据，评价内容不代表你的真实作答。'
  }
  return '本评价仅供练习参考，不代表真实面试官结论。'
}
