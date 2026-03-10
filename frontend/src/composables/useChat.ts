import { ref, readonly, reactive } from 'vue'
import { v4 as uuidv4 } from 'uuid'
import type { Message, Thread } from '../types'
import { userId } from './useThreads'

const API_BASE = import.meta.env.VITE_API_URL ?? '/api'

export function useChat() {
  const streaming = ref(false)
  const error = ref<string | null>(null)
  const activeNodes = ref<string[]>([])

  async function sendMessage(thread: Thread, content: string): Promise<void> {
    error.value = null

    const userMsg: Message = reactive({
      id: uuidv4(), role: 'user', content, chapter: thread.chapter, timestamp: new Date(),
    })
    thread.messages.push(userMsg)

    // Use reactive() so Vue tracks mutations on .content, .streaming, .nodes
    const assistantMsg: Message = reactive({
      id: uuidv4(), role: 'assistant', content: '', streaming: true,
      nodes: [], chunks: [], cot: [], chapter: thread.chapter, timestamp: new Date(),
    })
    thread.messages.push(assistantMsg)

    // Hold a direct reference — no index lookups that could go stale
    const msg = assistantMsg

    streaming.value = true
    activeNodes.value = []

    const url = `${API_BASE}/stream`
    const body = JSON.stringify({
      user_id: userId,
      messages: thread.messages.filter(m => m.role === 'user').map(m => m.content),
      thread_id: thread.id,
      chapter: thread.chapter,
    })
    console.log(`[CHAT] POST ${url}  body=`, body)

    try {
      const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
      })

      console.log(`[CHAT] Response status=${response.status}  ok=${response.ok}  hasBody=${!!response.body}`)

      if (!response.ok || !response.body) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`)
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let chunkCount = 0
      let blockCount = 0

      while (true) {
        const { done, value } = await reader.read()
        if (done) {
          console.log(`[CHAT] Stream ended. chunks=${chunkCount} blocks=${blockCount} bufferLeft=${JSON.stringify(buffer)}`)
          break
        }

        const raw = decoder.decode(value, { stream: true })
        chunkCount++
        console.log(`[CHAT] Raw chunk #${chunkCount} (${raw.length} bytes):`, JSON.stringify(raw.slice(0, 80)))

        buffer += raw
        const blocks = buffer.split('\r\n\r\n')
        buffer = blocks.pop() ?? ''

        for (const block of blocks) {
          if (!block.trim()) continue
          blockCount++

          let eventType = 'message'
          let dataLine = ''

          for (const line of block.split('\r\n')) {
            if (line.startsWith('event:')) eventType = line.slice(6).trim()
            else if (line.startsWith('data:')) dataLine = line.slice(5).trim()
          }

          // Skip SSE comments like ": ping - ..."
          if (!dataLine) continue

          console.log(`[CHAT] Block #${blockCount} event=${eventType} data=${dataLine.slice(0, 60)}`)

          try {
            const parsed = JSON.parse(dataLine) as Record<string, unknown>

            if (eventType === 'token') {
              msg.content += parsed.token as string
            } else if (eventType === 'cot_step') {
              const step = parsed as unknown as import('../types').CotStep
              const existing = msg.cot!.findIndex(s => s.node === step.node && s.status === 'running')
              if (step.status === 'done' && existing !== -1) {
                msg.cot!.splice(existing, 1, step)
              } else if (existing === -1) {
                msg.cot!.push(step)
              }
            } else if (eventType === 'cot_commentary') {
              // Patch the matching done step with the narrative commentary
              const { node, text } = parsed as { node: string; text: string }
              const idx = msg.cot!.findIndex(s => s.node === node && s.status === 'done')
              if (idx !== -1) {
                msg.cot![idx] = { ...msg.cot![idx], commentary: text }
              }
            } else if (eventType === 'chunks') {
              const incoming = parsed.chunks as string[]
              console.log(`[CHAT] chunks received: ${incoming.length}`)
              msg.chunks = incoming
            } else if (eventType === 'node_start') {
              const node = parsed.node as string
              console.log(`[CHAT] node_start: ${node}`)
              activeNodes.value = [...activeNodes.value, node]
              msg.nodes!.push(node)
            } else if (eventType === 'final') {
              console.log(`[CHAT] final: ${(parsed.response as string)?.length} chars`)
              if (!msg.content) {
                msg.content = parsed.response as string
              }
            } else if (eventType === 'done') {
              console.log(`[CHAT] done`)
              msg.streaming = false
              streaming.value = false
              activeNodes.value = []
            }
          } catch (e) {
            console.error(`[CHAT] JSON parse error:`, dataLine.slice(0, 80), e)
          }
        }
      }
    } catch (e: unknown) {
      console.error('[CHAT] Fetch error:', e)
      error.value = e instanceof Error ? e.message : String(e)
      msg.content = `⚠️ Error: ${error.value}`
      msg.streaming = false
    } finally {
      msg.streaming = false
      streaming.value = false
      activeNodes.value = []
      console.log(`[CHAT] Finally — content length=${msg.content.length}`)
    }
  }

  return {
    streaming: readonly(streaming),
    error: readonly(error),
    activeNodes: readonly(activeNodes),
    sendMessage,
  }
}
