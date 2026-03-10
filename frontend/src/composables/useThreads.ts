import { ref, readonly, computed } from 'vue'
import { v4 as uuidv4 } from 'uuid'
import type { Thread, Chapter, Message } from '../types'
import { CHAPTERS } from '../types'

const API_BASE = import.meta.env.VITE_API_URL ?? '/api'

// Stable anonymous user id persisted in localStorage
const USER_ID_KEY = 'rpg-user-id'
function getOrCreateUserId(): string {
  let id = localStorage.getItem(USER_ID_KEY)
  if (!id) { id = uuidv4(); localStorage.setItem(USER_ID_KEY, id) }
  return id
}
export const userId = getOrCreateUserId()

const threads = ref<Thread[]>([])
const activeThreadId = ref<string | null>(null)
const loading = ref(false)

// ── API helpers ───────────────────────────────────────────────────────────────

function toThread(raw: Record<string, unknown>): Thread {
  return {
    id: raw.id as string,
    label: raw.label as string,
    chapter: raw.chapter as Chapter,
    createdAt: new Date(raw.created_at as string),
    messages: ((raw.messages ?? []) as Record<string, unknown>[]).map(toMessage),
  }
}

function toMessage(raw: Record<string, unknown>): Message {
  return {
    id: raw.id as string,
    role: raw.role as 'user' | 'assistant',
    content: raw.content as string,
    nodes: (raw.nodes ?? []) as string[],
    chunks: (raw.chunks ?? []) as string[],
    cot: (raw.cot ?? []) as import('../types').CotStep[],
    timestamp: new Date(raw.created_at as string),
  }
}

export function useThreads() {
  // Load all threads from backend for this user
  async function loadThreads() {
    loading.value = true
    try {
      const res = await fetch(`${API_BASE}/threads/${userId}`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json() as Record<string, unknown>[]
      threads.value = data.map(toThread)
      if (!activeThreadId.value && threads.value.length > 0) {
        activeThreadId.value = threads.value[0].id
      }
    } catch (e) {
      console.error('[useThreads] loadThreads failed', e)
    } finally {
      loading.value = false
    }
  }

  async function createThread(chapter: Chapter = 'global'): Promise<Thread> {
    const chapterInfo = CHAPTERS.find(c => c.value === chapter)
    const label = `${chapterInfo?.icon ?? ''} ${chapterInfo?.label ?? chapter} — ${new Date().toLocaleDateString()}`
    const thread_id = uuidv4()

    const res = await fetch(`${API_BASE}/threads`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: userId, thread_id, label, chapter }),
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const raw = await res.json() as Record<string, unknown>
    const thread = toThread(raw)
    threads.value.unshift(thread)
    activeThreadId.value = thread.id
    return thread
  }

  async function deleteThread(id: string) {
    await fetch(`${API_BASE}/threads/${userId}/${id}`, { method: 'DELETE' })
    threads.value = threads.value.filter(t => t.id !== id)
    if (activeThreadId.value === id) {
      activeThreadId.value = threads.value[0]?.id ?? null
    }
  }

  function selectThread(id: string) {
    activeThreadId.value = id
  }

  // No-op kept for compatibility — persistence is done by the backend on each message
  function persistThread() {}

  const activeThread = computed(() =>
    threads.value.find(t => t.id === activeThreadId.value) ?? null
  )

  return {
    threads: readonly(threads),
    activeThreadId: readonly(activeThreadId),
    activeThread,
    loading: readonly(loading),
    loadThreads,
    createThread,
    selectThread,
    deleteThread,
    persistThread,
  }
}
