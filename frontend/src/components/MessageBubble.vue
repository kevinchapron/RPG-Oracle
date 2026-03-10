<template>
  <div class="message-bubble" :class="msg.role">
    <!-- User message -->
    <template v-if="msg.role === 'user'">
      <div class="bubble user-bubble">
        <p>{{ msg.content }}</p>
      </div>
      <div class="meta">
        <span class="chapter-tag" v-if="msg.chapter">{{ chapterIcon }} {{ chapterLabel }}</span>
        <span class="time">{{ timeStr }}</span>
      </div>
    </template>

    <!-- Assistant message -->
    <template v-else>
      <div class="assistant-header">
        <span class="sigil">✦</span>
        <span class="name">Keeper's Oracle</span>
        <span class="chapter-tag" v-if="msg.chapter">{{ chapterIcon }} {{ chapterLabel }}</span>
      </div>

      <!-- Node pipeline — click to open CoT drawer -->
      <div
        v-if="msg.nodes && msg.nodes.length"
        class="node-pipeline"
        :class="{ clickable: msg.cot && msg.cot.length }"
        :title="msg.cot?.length ? 'Click to inspect chain of thought' : ''"
        @click="msg.cot?.length && (showCot = true)"
      >
        <span
          v-for="(node, i) in uniqueNodes"
          :key="i"
          class="node-badge"
          :class="{ last: i === uniqueNodes.length - 1 && msg.streaming }"
        >
          {{ formatNode(node) }}
          <span v-if="i < uniqueNodes.length - 1" class="arrow">→</span>
        </span>
        <span v-if="msg.streaming" class="pulse-dot" />
        <span v-if="msg.cot?.length && !msg.streaming" class="cot-hint">⛓</span>
      </div>

      <div class="bubble assistant-bubble">
        <!-- Streaming cursor while waiting for first token -->
        <span v-if="msg.streaming && !msg.content" class="thinking">
          <span class="dot" /><span class="dot" /><span class="dot" />
        </span>
        <!-- Markdown rendered content -->
        <div v-else class="md-content" v-html="rendered" />
        <span v-if="msg.streaming && msg.content" class="cursor">▍</span>
      </div>

      <!-- Retrieved chunks panel -->
      <div v-if="msg.chunks && msg.chunks.length" class="chunks-wrapper">
        <button class="chunks-toggle" @click="showChunks = !showChunks">
          <span>📄 {{ msg.chunks.length }} source chunk{{ msg.chunks.length > 1 ? 's' : '' }}</span>
          <span class="toggle-arrow">{{ showChunks ? '▲' : '▼' }}</span>
        </button>
        <div v-if="showChunks" class="chunks-list">
          <div v-for="(chunk, i) in msg.chunks" :key="i" class="chunk-item">
            <div class="chunk-index">#{{ i + 1 }}</div>
            <pre class="chunk-text">{{ chunk }}</pre>
          </div>
        </div>
      </div>

      <div class="meta">
        <span class="time">{{ timeStr }}</span>
      </div>

      <!-- Chain of Thought drawer -->
      <ChainOfThought
        :open="showCot"
        :steps="msg.cot ?? []"
        @close="showCot = false"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { CHAPTERS } from '../types'
import type { Message } from '../types'
import ChainOfThought from './ChainOfThought.vue'

const props = defineProps<{ msg: Message }>()
const showChunks = ref(false)
const showCot = ref(false)

const chapterInfo = computed(() => CHAPTERS.find((c) => c.value === props.msg.chapter))
const chapterIcon = computed(() => chapterInfo.value?.icon ?? '')
const chapterLabel = computed(() => chapterInfo.value?.label ?? '')

const timeStr = computed(() =>
  props.msg.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
)

const uniqueNodes = computed(() => [...new Set(props.msg.nodes ?? [])])

const rendered = computed(() => {
  const raw = marked.parse(props.msg.content, { async: false }) as string
  return DOMPurify.sanitize(raw)
})

function formatNode(name: string): string {
  return name
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}
</script>

<style scoped>
.message-bubble {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-width: 100%;
}

/* ── User ── */
.message-bubble.user {
  align-items: flex-end;
}

.user-bubble {
  background: var(--accent-dim);
  border: 1px solid var(--accent);
  border-radius: var(--radius-lg) var(--radius-lg) var(--radius-sm) var(--radius-lg);
  color: var(--text-primary);
  max-width: 72%;
  padding: 10px 14px;
  font-family: var(--font-body);
  font-size: 1em;
  line-height: 1.55;
}

/* ── Assistant ── */
.message-bubble.assistant {
  align-items: flex-start;
}

.assistant-header {
  display: flex;
  align-items: center;
  gap: 6px;
  font-family: var(--font-display);
  font-size: 0.75em;
  letter-spacing: 0.1em;
  color: var(--gold);
  text-transform: uppercase;
}

.sigil { color: var(--accent); font-size: 1.2em; }

.assistant-bubble {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm) var(--radius-lg) var(--radius-lg) var(--radius-lg);
  padding: 14px 18px;
  max-width: 90%;
  position: relative;
  box-shadow: var(--shadow-card);
}

/* ── Node pipeline ── */
.node-pipeline {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  margin-bottom: 4px;
}
.node-pipeline.clickable {
  cursor: pointer;
  border-radius: var(--radius-sm);
  padding: 2px 4px;
  margin: -2px -4px 2px -4px;
  transition: background 0.15s;
}
.node-pipeline.clickable:hover {
  background: var(--bg-input);
}
.cot-hint {
  font-size: 0.75em;
  margin-left: 4px;
  opacity: 0.6;
}

.node-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: 20px;
  color: var(--text-muted);
  font-family: var(--font-display);
  font-size: 0.65em;
  letter-spacing: 0.06em;
  padding: 2px 8px;
}

.node-badge.last {
  border-color: var(--accent-dim);
  color: var(--accent);
}

.arrow { color: var(--text-faint); }

/* ── Thinking dots ── */
.thinking {
  display: flex;
  gap: 5px;
  padding: 4px 0;
}

.dot {
  width: 7px;
  height: 7px;
  background: var(--accent);
  border-radius: 50%;
  animation: bounce 1.2s infinite ease-in-out;
}
.dot:nth-child(2) { animation-delay: 0.2s; }
.dot:nth-child(3) { animation-delay: 0.4s; }

@keyframes bounce {
  0%, 80%, 100% { transform: scale(0.7); opacity: 0.4; }
  40% { transform: scale(1); opacity: 1; }
}

/* ── Streaming cursor ── */
.cursor {
  display: inline-block;
  color: var(--accent);
  animation: blink 1s step-end infinite;
  margin-left: 2px;
}
@keyframes blink { 50% { opacity: 0; } }

/* ── Pulse dot (node running indicator) ── */
.pulse-dot {
  width: 7px;
  height: 7px;
  background: var(--accent);
  border-radius: 50%;
  animation: pulse 1.2s infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.3; transform: scale(0.7); }
}

/* ── Meta ── */
.meta {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.72em;
  color: var(--text-faint);
}

.chapter-tag {
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: 20px;
  padding: 1px 7px;
  color: var(--text-muted);
}

.time { font-family: var(--font-mono); }

/* ── Retrieved chunks ── */
.chunks-wrapper {
  max-width: 90%;
  margin-top: 4px;
}

.chunks-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  color: var(--text-muted);
  font-family: var(--font-display);
  font-size: 0.68em;
  letter-spacing: 0.06em;
  padding: 4px 10px;
  cursor: pointer;
  transition: border-color 0.2s;
}
.chunks-toggle:hover { border-color: var(--accent-dim); color: var(--accent); }
.toggle-arrow { font-size: 0.8em; }

.chunks-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
  max-height: 320px;
  overflow-y: auto;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 8px;
  background: var(--bg-deep);
}

.chunk-item {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.chunk-index {
  min-width: 24px;
  color: var(--accent);
  font-family: var(--font-mono);
  font-size: 0.7em;
  padding-top: 2px;
}

.chunk-text {
  font-family: var(--font-mono);
  font-size: 0.72em;
  color: var(--text-muted);
  white-space: pre-wrap;
  word-break: break-word;
  margin: 0;
  line-height: 1.5;
  border-left: 2px solid var(--border);
  padding-left: 8px;
}
</style>

