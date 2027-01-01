/** The workflow phase that the conversation is in, and the model that it runs on. */
export type Phase = { skill: string; model: 'opus' | 'sonnet' }

declare module 'claude-code' {
  interface PluginState {
    phiwer: { phase: Phase | null }
  }
}
