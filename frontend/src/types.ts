export type Chapter =
  | 'global'
  | 'peru'
  | 'america'
  | 'england'
  | 'egypt'
  | 'kenya'
  | 'china'
  | 'australia'

export interface ChapterInfo {
  value: Chapter
  label: string
  icon: string
}

export const CHAPTERS: ChapterInfo[] = [
  { value: 'global',    label: 'Global',    icon: '🌐' },
  { value: 'peru',      label: 'Peru',      icon: '🏔️' },
  { value: 'america',   label: 'America',   icon: '🗽' },
  { value: 'england',   label: 'England',   icon: '🎩' },
  { value: 'egypt',     label: 'Egypt',     icon: '🏺' },
  { value: 'kenya',     label: 'Kenya',     icon: '🌍' },
  { value: 'china',     label: 'China',     icon: '🏯' },
  { value: 'australia', label: 'Australia', icon: '🦘' },
]

export type NodeStatus = 'idle' | 'running' | 'done'

export interface StreamEvent {
  event: 'token' | 'node_start' | 'final' | 'done'
  data: Record<string, unknown>
}

export interface CotStep {
  node: string
  status: 'running' | 'done'
  inputs?: Record<string, unknown>
  outputs?: Record<string, unknown>
  elapsed?: number
  commentary?: string   // Lovecraftian narrative sentence from LLM
}

export interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  streaming?: boolean
  nodes?: string[]
  chunks?: string[]
  cot?: CotStep[]          // chain-of-thought trace
  chapter?: Chapter
  timestamp: Date
}

export interface Thread {
  id: string
  label: string
  chapter: Chapter
  messages: Message[]
  createdAt: Date
}
