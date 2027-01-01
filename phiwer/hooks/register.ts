// The model of each workflow phase. A skill's `model:` holds for one turn only, so this mod names the model on every
// request of the main conversation, from the typed command until /clear or until the user picks a model.
import type { EngineInterface, Register } from 'claude-code'

import type { Phase } from '../types'

const MODELS: Record<string, Phase['model']> = {
  'phiwer:wf-discover': 'opus',
  'phiwer:wf-design': 'opus',
  'phiwer:wf-build': 'sonnet',
  'phiwer:wf-close': 'sonnet',
}

// Kept with the transcript: a resume brings the phase back, and /clear starts without it.
const PHASE = { plugin: 'phiwer', key: 'phase' } as const

async function set($: EngineInterface, phase: Phase | null) {
  await $.state.set(PHASE, phase, { lasts: 'transcript' })
  $.ui.status(phase ? `${phase.skill}: ${phase.model}` : undefined)
}

export const register: Register = on => {
  on('command.run', async ($, e, next) => {
    const model = MODELS[e.command]
    if (model) await set($, { skill: e.command.replace('phiwer:', ''), model })
    return next(e)
  }).catch(($, e, next) => next(e))

  on('session.end', async ($, e, next) => {
    if (e.reason === 'clear') await set($, null)
    return next(e)
  })

  on('classic.PostModelSwitch', async ($, e, next) => {
    if (e.source !== 'auto' && e.source !== 'resume') await set($, null)
    return next(e)
  })

  on('turn.step', async function* ($, e, next) {
    const phase = e.agentId ? null : (await $.state.get(PHASE)).value
    // A session model of the same family stays: `opus` would take the 1M context away from `opus[1m]`.
    if (!phase || e.model.includes(phase.model)) return yield* next(e)
    return yield* next({ ...e, model: phase.model })
  })
}
