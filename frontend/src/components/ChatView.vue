<template>
  <div class="chat-view">
    <!-- Empty state -->
    <div v-if="!thread" class="empty-state">
      <div class="sigil-large">✦</div>
      <h2>No session open</h2>
      <p>Create a new thread from the sidebar to begin your inquiry.</p>
    </div>

    <template v-else>
      <!-- Thread header -->
      <div class="chat-header">
        <div class="header-left">
          <span class="thread-label">{{ thread.label }}</span>
          <span class="thread-id" @click="copyId" :title="'Click to copy thread ID'">
            ID: {{ thread.id.slice(0, 8) }}…
            <span class="copy-hint">{{ copied ? '✓ copied' : '⧉' }}</span>
          </span>
        </div>
        <div class="header-right">
          <!-- Active node indicator -->
          <Transition name="fade">
            <div v-if="streaming && activeNodes.length" class="active-node-bar">
              <span class="pulse-dot" />
              <span>{{ formatNode(activeNodes[activeNodes.length - 1]) }}</span>
            </div>
          </Transition>
        </div>
      </div>

      <!-- Messages -->
      <div class="messages" ref="messagesEl">
        <TransitionGroup name="msg" tag="div" class="messages-inner">
          <MessageBubble
            v-for="msg in thread.messages"
            :key="msg.id"
            :msg="msg"
          />
        </TransitionGroup>
        <div ref="bottomEl" />
      </div>

      <!-- Input area -->
      <div class="input-area">
        <div v-if="error" class="error-bar">⚠ {{ error }}</div>
        <div class="input-row">
          <textarea
            ref="inputEl"
            v-model="draft"
            class="input-box"
            placeholder="Ask the Oracle…"
            rows="1"
            :disabled="streaming"
            @keydown.enter.exact.prevent="submit"
            @keydown.enter.shift.exact="draft += '\n'"
            @input="autoResize"
          />
          <button class="send-btn" :disabled="streaming || !draft.trim()" @click="submit">
            <span v-if="streaming" class="spinner" />
            <span v-else>↑</span>
          </button>
        </div>
        <div class="input-hint">Enter to send · Shift+Enter for new line</div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, nextTick } from 'vue'
import MessageBubble from './MessageBubble.vue'
import { useChat } from '../composables/useChat'
import type { Thread } from '../types'

const props = defineProps<{ thread: Thread | null }>()

const { streaming, error, activeNodes, sendMessage } = useChat()

const draft = ref('')
const copied = ref(false)
const inputEl = ref<HTMLTextAreaElement | null>(null)
const messagesEl = ref<HTMLDivElement | null>(null)
const bottomEl = ref<HTMLDivElement | null>(null)

function formatNode(name: string): string {
  return name.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

async function submit() {
  if (!props.thread || !draft.value.trim() || streaming.value) return
  const text = draft.value.trim()
  draft.value = ''
  resetResize()
  await sendMessage(props.thread, text)
}

function autoResize() {
  if (!inputEl.value) return
  inputEl.value.style.height = 'auto'
  inputEl.value.style.height = Math.min(inputEl.value.scrollHeight, 160) + 'px'
}

function resetResize() {
  if (!inputEl.value) return
  inputEl.value.style.height = 'auto'
}

function copyId() {
  if (!props.thread) return
  navigator.clipboard.writeText(props.thread.id)
  copied.value = true
  setTimeout(() => (copied.value = false), 1800)
}

// Auto-scroll to bottom on new messages
watch(
  () => props.thread?.messages.length,
  async () => {
    await nextTick()
    bottomEl.value?.scrollIntoView({ behavior: 'smooth' })
  },
)

// Also scroll while streaming content grows
watch(
  () => props.thread?.messages.at(-1)?.content,
  async () => {
    await nextTick()
    bottomEl.value?.scrollIntoView({ behavior: 'smooth' })
  },
)
</script>

<style scoped>
.chat-view {
  display: flex;
  flex-direction: column;
  height: 100%;
  overflow: hidden;
}

/* ── Empty state ── */
.empty-state {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: var(--text-muted);
  text-align: center;
  padding: 2rem;
}

.sigil-large {
  font-size: 3rem;
  color: var(--accent-dim);
  animation: slow-spin 20s linear infinite;
}

@keyframes slow-spin { to { transform: rotate(360deg); } }

.empty-state h2 {
  font-family: var(--font-display);
  font-size: 1.1em;
  color: var(--text-muted);
  letter-spacing: 0.08em;
}

.empty-state p { font-size: 0.9em; }

/* ── Header ── */
.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 18px;
  border-bottom: 1px solid var(--border);
  background: var(--bg-surface);
  flex-shrink: 0;
  gap: 12px;
}

.header-left {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.thread-label {
  font-family: var(--font-display);
  font-size: 0.85em;
  letter-spacing: 0.06em;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.thread-id {
  font-family: var(--font-mono);
  font-size: 0.7em;
  color: var(--text-faint);
  cursor: pointer;
  user-select: none;
  transition: color var(--transition);
}
.thread-id:hover { color: var(--text-muted); }
.copy-hint { margin-left: 4px; color: var(--accent-dim); }

.active-node-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  background: var(--accent-glow);
  border: 1px solid var(--accent-dim);
  border-radius: 20px;
  padding: 3px 10px;
  font-size: 0.72em;
  font-family: var(--font-display);
  letter-spacing: 0.06em;
  color: var(--accent);
  white-space: nowrap;
}

.pulse-dot {
  width: 6px;
  height: 6px;
  background: var(--accent);
  border-radius: 50%;
  animation: pulse 1.2s infinite;
  flex-shrink: 0;
}
@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50%       { opacity: 0.3; transform: scale(0.6); }
}

/* ── Messages ── */
.messages {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
}

.messages-inner {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

/* ── Input area ── */
.input-area {
  flex-shrink: 0;
  border-top: 1px solid var(--border);
  padding: 12px 18px 14px;
  background: var(--bg-surface);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.error-bar {
  background: var(--red-dim);
  border: 1px solid var(--red);
  border-radius: var(--radius-sm);
  color: #e8a0a0;
  font-size: 0.82em;
  padding: 5px 10px;
}

.input-row {
  display: flex;
  gap: 8px;
  align-items: flex-end;
}

.input-box {
  flex: 1;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  color: var(--text-primary);
  font-family: var(--font-body);
  font-size: 1em;
  line-height: 1.55;
  outline: none;
  padding: 9px 13px;
  resize: none;
  transition: border-color var(--transition), box-shadow var(--transition);
  overflow-y: hidden;
}

.input-box::placeholder { color: var(--text-faint); }

.input-box:focus {
  border-color: var(--accent-dim);
  box-shadow: 0 0 0 2px var(--accent-glow);
}

.input-box:disabled { opacity: 0.5; cursor: not-allowed; }

.send-btn {
  background: var(--accent-dim);
  border: 1px solid var(--accent);
  border-radius: var(--radius-md);
  color: var(--text-primary);
  cursor: pointer;
  font-size: 1.2em;
  height: 40px;
  width: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: background var(--transition), box-shadow var(--transition);
}

.send-btn:hover:not(:disabled) {
  background: var(--accent);
  box-shadow: var(--shadow-glow);
}

.send-btn:disabled { opacity: 0.4; cursor: not-allowed; }

.spinner {
  width: 14px;
  height: 14px;
  border: 2px solid var(--text-faint);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
  display: inline-block;
}
@keyframes spin { to { transform: rotate(360deg); } }

.input-hint {
  font-size: 0.68em;
  color: var(--text-faint);
  text-align: right;
  font-family: var(--font-mono);
}

/* ── Transitions ── */
.fade-enter-active, .fade-leave-active { transition: opacity 0.2s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }

.msg-enter-active { transition: opacity 0.25s, transform 0.25s; }
.msg-enter-from   { opacity: 0; transform: translateY(10px); }
</style>

