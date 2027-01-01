// Run with: claude plugin test phiwer
import { expect, test } from 'claude-code/testing'

const ran = (command: string) =>
  ({ command, args: '', origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 80 } }) as const

/** Answers beneath the plugin, and collects the model that each request names. */
function beneath(on: any, status: (string | undefined)[] = [], session = 'claude-opus-5-6'): string[] {
  const asked: string[] = []
  on('command.run', () => ({ text: '' }))
  on('session.model', () => ({ value: session }))
  on('prompt.submit', (_: unknown, e: { text: string; context?: string[] }) => ({ text: e.text, context: e.context }))
  on('prompt.attachment', (_: unknown, e: { text: string }) => ({ text: e.text }))
  on('session.end', (_: unknown, e: { sessionId: string }) => ({ sessionId: e.sessionId }))
  on('ui.status', (_: unknown, e: { text?: string }) => {
    status.push(e.text)
    return { value: undefined }
  })
  on('classic.PostModelSwitch', () => ({}))
  on('turn.step', async function* (_: unknown, e: { turnId: string; index: number; model: string }) {
    asked.push(e.model)
    return { turnId: e.turnId, index: e.index, answer: '', toolUses: [] } as any
  })
  return asked
}

async function step($: any, model: string, agentId?: string) {
  for await (const _ of $.turn.step({ turnId: 't', index: 0, model, messageCount: 1, ...(agentId && { agentId }) })) {
  }
}

test('each phase command sets the model of its phase', async ($, on) => {
  const asked = beneath(on)
  for (const [command, model] of [['wf-build', 'sonnet'], ['wf-design', 'opus'], ['wf-close', 'sonnet'], ['wf-discover', 'opus']]) {
    await $.command.run(ran(`phiwer:${command}`))
    await step($, 'claude-haiku-5-5')
    expect(asked.at(-1)).toEqual(model)
  }
})

test('the model stays for the turns after the command, and other commands keep it', async ($, on) => {
  const asked = beneath(on)
  await $.command.run(ran('phiwer:wf-build'))
  await $.command.run(ran('compact'))
  await step($, 'claude-opus-5-6')
  await step($, 'claude-opus-5-6')
  expect(asked).toEqual(['sonnet', 'sonnet'])
})

test('a subagent keeps its own model', async ($, on) => {
  const asked = beneath(on)
  await $.command.run(ran('phiwer:wf-build'))
  await step($, 'claude-haiku-5-5', 'agent-1')
  expect(asked).toEqual(['claude-haiku-5-5'])
})

test('a session model of the same family is left as it is', async ($, on) => {
  const asked = beneath(on)
  await $.command.run(ran('phiwer:wf-design'))
  await step($, 'claude-opus-5-6[1m]')
  expect(asked).toEqual(['claude-opus-5-6[1m]'])
})

test('/clear ends the phase', async ($, on) => {
  const asked = beneath(on)
  await $.command.run(ran('phiwer:wf-build'))
  await $.session.end({ reason: 'clear', sessionId: 's', resume: { id: 's' } } as any)
  await step($, 'claude-opus-5-6')
  expect(asked).toEqual(['claude-opus-5-6'])
})

test('a model that the user picks ends the phase, a fallback does not', async ($, on) => {
  const asked = beneath(on)
  await $.command.run(ran('phiwer:wf-build'))
  await $.classic.PostModelSwitch({ source: 'auto' } as any)
  await step($, 'claude-opus-5-6')
  await $.classic.PostModelSwitch({ source: 'command' } as any)
  await step($, 'claude-opus-5-6')
  expect(asked).toEqual(['sonnet', 'claude-opus-5-6'])
})

test("a project's own command of the same name changes nothing", async ($, on) => {
  const asked = beneath(on)
  await $.command.run(ran('wf-build'))
  await step($, 'claude-opus-5-6')
  expect(asked).toEqual(['claude-opus-5-6'])
})

test('the status line names the phase and its model, and /clear takes it away', async ($, on) => {
  const status: (string | undefined)[] = []
  beneath(on, status)
  await $.command.run(ran('phiwer:wf-build'))
  await $.session.end({ reason: 'clear', sessionId: 's', resume: { id: 's' } } as any)
  expect(status).toEqual(['wf-build: sonnet', undefined])
})

const submit = ($: any) => $.prompt.submit({ text: '/x', origin: { kind: 'composer' }, wait: false })
const attach = ($: any, type: string, text: string, agentId?: string) =>
  $.prompt.attachment({ type, text, ...(agentId && { agentId }) })

const POWERED = 'You are powered by the model named Opus 5.6. The exact model ID is claude-opus-5-6.'
const TRAILER = 'Attribution for git commits and pull requests:\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>'

test('the model is told that it is the phase model, and signs as it', async ($, on) => {
  beneath(on)
  await $.command.run(ran('phiwer:wf-build'))
  expect((await attach($, 'model', POWERED)).text).toEqual('You are powered by Claude Sonnet.')
  expect((await attach($, 'any', TRAILER)).text).toContain('Co-Authored-By: Claude Sonnet <noreply@anthropic.com>')
})

test('a subagent, another reminder and a same-family session are told nothing new', async ($, on) => {
  beneath(on)
  await $.command.run(ran('phiwer:wf-build'))
  expect((await attach($, 'model', POWERED, 'agent-1')).text).toEqual(POWERED)
  expect((await attach($, 'any', 'Claude Opus wrote this')).text).toEqual('Claude Opus wrote this')
  await $.command.run(ran('phiwer:wf-design'))
  expect((await attach($, 'model', POWERED)).text).toEqual(POWERED)
})

test('the command that changes the answering model says so once', async ($, on) => {
  beneath(on)
  await $.command.run(ran('phiwer:wf-build'))
  expect((await submit($)).context?.join()).toContain('Claude Sonnet')
  expect((await submit($)).context).toEqual(undefined)
  await $.command.run(ran('phiwer:wf-design'))
  expect((await submit($)).context?.join()).toContain('Claude Opus')
})

test('a command that leaves the session model says nothing', async ($, on) => {
  beneath(on)
  await $.command.run(ran('phiwer:wf-design'))
  expect((await submit($)).context).toEqual(undefined)
})

test('with the setting off, the plugin leaves the model alone', { options: { phaseModels: false } }, async ($, on) => {
  const status: (string | undefined)[] = []
  const asked = beneath(on, status)
  await $.command.run(ran('phiwer:wf-build'))
  await step($, 'claude-opus-5-6')
  expect(asked).toEqual(['claude-opus-5-6'])
  expect(status).toEqual([])
  expect((await attach($, 'model', POWERED)).text).toEqual(POWERED)
})
