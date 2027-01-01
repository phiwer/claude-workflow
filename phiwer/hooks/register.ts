// The model of each workflow phase. A skill's `model:` holds for one turn only, so this mod names the model on every
// request of the main conversation, from the typed command until /clear or until the user picks a model.
// The engine still tells that model that it is the session's one, so the mod corrects what is said. The userConfig
// field `phaseModels` turns all of it off.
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

const NAMES = { opus: 'Claude Opus', sonnet: 'Claude Sonnet' }

/** The family that answers: the phase's model, unless the session's is of it or there is no phase. */
function answering(session: string, phase: Phase | null | undefined): string | undefined {
  return phase && !session.includes(phase.model) ? phase.model : /opus|sonnet|haiku|fable/.exec(session)?.[0]
}

export const register: Register = (on, options) => {
  if (options.phaseModels === false) return

  // What the next prompt tells the model: the reminders that name it are not sent again when the phase changes.
  let note: string | undefined
  on('command.run', async ($, e, next) => {
    const model = MODELS[e.command]
    if (model) {
      const session = await $.session.model()
      const before = (await $.state.get(PHASE)).value
      const phase = { skill: e.command.replace('phiwer:', ''), model }
      await set($, phase)
      if (answering(session, before) !== answering(session, phase)) {
        note = `From here on this conversation is answered by ${NAMES[model]}, whatever an earlier message says. ` +
          `Where a commit message or pull request names the Claude model, name ${NAMES[model]}.`
      }
    }
    return next(e)
  }).catch(($, e, next) => next(e))

  on('prompt.submit', ($, e, next) => {
    if (!note) return next(e)
    const context = [...(e.context ?? []), note]
    note = undefined
    return next({ ...e, context })
  }).catch(($, e, next) => next(e))

  on('prompt.attachment', async ($, e, next) => {
    const phase = e.agentId ? null : (await $.state.get(PHASE)).value
    if (!phase || (await $.session.model()).includes(phase.model)) return next(e)
    const name = NAMES[phase.model]
    if (e.type === 'model') return next({ ...e, text: `You are powered by ${name}.` })
    if (!e.text.startsWith('Attribution for git')) return next(e)
    return next({ ...e, text: e.text.replace(/(Co-Authored-By: )Claude [^<\n]*?( <)/g, `$1${name}$2`) })
  })

  on('session.end', async ($, e, next) => {
    if (e.reason === 'clear') {
      note = undefined
      await set($, null)
    }
    return next(e)
  })

  on('classic.PostModelSwitch', async ($, e, next) => {
    if (e.source !== 'auto' && e.source !== 'resume') {
      note = undefined
      await set($, null)
    }
    return next(e)
  })

  on('turn.step', async function* ($, e, next) {
    const phase = e.agentId ? null : (await $.state.get(PHASE)).value
    // A session model of the same family stays: `opus` would take the 1M context away from `opus[1m]`.
    if (!phase || e.model.includes(phase.model)) return yield* next(e)
    return yield* next({ ...e, model: phase.model })
  })
}
