<template>
  <!-- Backdrop -->
  <Teleport to="body">
    <Transition name="cot-backdrop">
      <div v-if="open" class="cot-backdrop" @click="$emit('close')" />
    </Transition>

    <!-- Drawer -->
    <Transition name="cot-drawer">
      <div v-if="open" class="cot-drawer">
        <div class="cot-header">
          <span class="cot-title">⛓ Chain of Thought</span>
          <button class="cot-close" @click="$emit('close')">✕</button>
        </div>

        <div class="cot-body">
          <div
            v-for="(step, i) in steps"
            :key="i"
            class="cot-step"
            :class="[`node-${step.node}`, step.status]"
          >
            <!-- Step header -->
            <div class="step-header" @click="toggleStep(i)">
              <span class="step-icon">{{ nodeIcon(step.node) }}</span>
              <span class="step-name">{{ formatNode(step.node) }}</span>
              <span v-if="step.status === 'running'" class="step-running">
                <span class="pulse-dot" />running
              </span>
              <span v-else-if="step.elapsed !== undefined" class="step-elapsed">
                {{ step.elapsed }}s
              </span>
              <span class="step-toggle">{{ expanded[i] ? '▲' : '▼' }}</span>
            </div>

            <!-- Atmospheric commentary -->
            <div v-if="step.commentary" class="step-commentary">
              "{{ step.commentary }}"
            </div>

            <!-- Step body -->
            <Transition name="step-body">
              <div v-if="expanded[i]" class="step-body">
                <!-- Input -->
                <div v-if="step.inputs && Object.keys(step.inputs).length" class="step-section">
                  <div class="section-label">↘ Inputs</div>
                  <div class="section-content">
                    <div v-for="(val, key) in step.inputs" :key="key" class="kv-row">
                      <span class="kv-key">{{ key }}</span>
                      <span class="kv-val">{{ formatVal(val) }}</span>
                    </div>
                  </div>
                </div>

                <!-- Outputs -->
                <div v-if="step.outputs && hasOutputs(step)" class="step-section">
                  <div class="section-label">↗ Outputs</div>

                  <!-- Translation output -->
                  <div v-if="step.node === 'translate_query'" class="translation-out">
                    <span class="translation-label">🇬🇧 English</span>
                    <span class="translation-text">{{ step.outputs?.query_en || '—' }}</span>
                  </div>

                  <!-- Subchapters pill list -->
                  <div v-else-if="step.node === 'retriever_classify_subchapters'" class="pill-list">
                    <span v-for="s in (step.outputs?.subchapters as string[])" :key="s" class="pill">{{ s }}</span>
                  </div>

                  <!-- Keywords pill list -->
                  <div v-else-if="step.node === 'extract_keywords'" class="pill-list">
                    <span v-for="k in (step.outputs?.keywords as string[])" :key="k" class="pill keyword">{{ k }}</span>
                  </div>

                  <!-- Chunks with preview -->
                  <div v-else-if="step.node === 'retriever_agent'" class="chunks-preview">
                    <div class="chunks-stat">
                      {{ (step.outputs?.chunks_retrieved as number) ?? 0 }} chunks retrieved
                    </div>
                    <div
                      v-for="(c, ci) in (step.outputs?.chunks as ChunkSummary[])"
                      :key="ci"
                      class="chunk-card"
                    >
                      <div class="chunk-meta">
                        <span class="chunk-badge">{{ c.chapter || '?' }}</span>
                        <span class="chunk-badge dim">{{ c.category || '?' }}</span>
                        <span v-if="c.source" class="chunk-badge dim">{{ c.source }}</span>
                      </div>
                      <pre class="chunk-preview-text">{{ c.preview }}</pre>
                    </div>
                  </div>

                  <!-- Masks agent response chars -->
                  <div v-else-if="step.node === 'masks_agent'" class="section-content">
                    <div class="kv-row">
                      <span class="kv-key">response_chars</span>
                      <span class="kv-val">{{ step.outputs?.response_chars }}</span>
                    </div>
                  </div>

                  <!-- Generic outputs fallback -->
                  <div v-else class="section-content">
                    <div v-for="(val, key) in step.outputs" :key="key" class="kv-row">
                      <span class="kv-key">{{ key }}</span>
                      <span class="kv-val">{{ formatVal(val) }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </Transition>
          </div>

          <div v-if="!steps.length" class="cot-empty">No trace available yet.</div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import type { CotStep } from '../types'

interface ChunkSummary {
  preview: string
  chapter: string
  category: string
  source: string
}

const props = defineProps<{
  open: boolean
  steps: CotStep[]
  activeNode?: string
}>()
defineEmits<{ close: [] }>()

const expanded = ref<boolean[]>([])

// Auto-expand all steps; auto-expand new ones as they arrive
watch(() => props.steps.length, (len) => {
  while (expanded.value.length < len) expanded.value.push(true)
})

// Auto-scroll to active node when a new step arrives
watch(() => props.steps, () => {
  // no-op — all expanded by default
}, { deep: true })

function toggleStep(i: number) {
  expanded.value[i] = !expanded.value[i]
}

function hasOutputs(step: CotStep): boolean {
  if (!step.outputs) return false
  return Object.keys(step.outputs).length > 0
}

function formatNode(name: string): string {
  const map: Record<string, string> = {
    input: 'Initial Request',
    translate_query: 'Translate Query',
    retriever_classify_subchapters: 'Classify Categories',
    extract_keywords: 'Extract Keywords',
    retriever_agent: 'Retrieve Documents',
    masks_agent: 'Generate Answer',
  }
  return map[name] ?? name.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())
}

function nodeIcon(name: string): string {
  const map: Record<string, string> = {
    input: '📥',
    translate_query: '🌐',
    retriever_classify_subchapters: '🏷️',
    extract_keywords: '🔑',
    retriever_agent: '🔍',
    masks_agent: '🧠',
  }
  return map[name] ?? '⚙️'
}

function formatVal(val: unknown): string {
  if (Array.isArray(val)) return val.length ? val.join(', ') : '—'
  if (val === null || val === undefined || val === '') return '—'
  // Strip Python enum repr like "Chapter.EGYPT" → "egypt"
  const s = String(val)
  const enumMatch = s.match(/^[A-Z][a-zA-Z]+\.(.+)$/)
  if (enumMatch) return enumMatch[1].toLowerCase()
  return s
}
</script>

<style scoped>
/* ── Backdrop ── */
.cot-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  z-index: 200;
}
.cot-backdrop-enter-active, .cot-backdrop-leave-active { transition: opacity 0.2s; }
.cot-backdrop-enter-from, .cot-backdrop-leave-to { opacity: 0; }

/* ── Drawer ── */
.cot-drawer {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  width: min(480px, 95vw);
  background: var(--bg-card);
  border-left: 1px solid var(--border);
  box-shadow: -8px 0 32px rgba(0,0,0,0.5);
  z-index: 201;
  display: flex;
  flex-direction: column;
}
.cot-drawer-enter-active, .cot-drawer-leave-active { transition: transform 0.25s cubic-bezier(.4,0,.2,1); }
.cot-drawer-enter-from, .cot-drawer-leave-to { transform: translateX(100%); }

/* ── Header ── */
.cot-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid var(--border);
  background: var(--bg-deep);
}
.cot-title {
  font-family: var(--font-display);
  font-size: 0.85em;
  letter-spacing: 0.1em;
  color: var(--gold);
  text-transform: uppercase;
}
.cot-close {
  background: none;
  border: none;
  color: var(--text-muted);
  font-size: 1em;
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 4px;
  transition: color 0.15s;
}
.cot-close:hover { color: var(--accent); }

/* ── Body ── */
.cot-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cot-empty {
  color: var(--text-faint);
  font-size: 0.8em;
  text-align: center;
  padding: 24px;
}

/* ── Steps ── */
.cot-step {
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--bg-deep);
  transition: border-color 0.2s;
}
.cot-step.running { border-color: var(--accent-dim); }
.cot-step.done { border-color: var(--border); }

.step-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  cursor: pointer;
  user-select: none;
  background: var(--bg-input);
  transition: background 0.15s;
}
.step-header:hover { background: var(--bg-card); }

.step-icon { font-size: 1em; }

.step-name {
  flex: 1;
  font-family: var(--font-display);
  font-size: 0.72em;
  letter-spacing: 0.08em;
  color: var(--text-primary);
  text-transform: uppercase;
}

.step-running {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 0.68em;
  color: var(--accent);
  font-family: var(--font-mono);
}
.step-elapsed {
  font-family: var(--font-mono);
  font-size: 0.68em;
  color: var(--text-faint);
}
.step-toggle {
  font-size: 0.65em;
  color: var(--text-faint);
}

/* ── Commentary ── */
.step-commentary {
  padding: 5px 12px 7px 36px;
  font-style: italic;
  font-size: 0.7em;
  color: var(--gold);
  line-height: 1.4;
  border-top: 1px solid var(--border);
  background: var(--bg-deep);
  opacity: 0.85;
}

/* ── Step body ── */
.step-body { padding: 10px 12px; display: flex; flex-direction: column; gap: 10px; }
.step-body-enter-active, .step-body-leave-active { transition: opacity 0.15s; overflow: hidden; }
.step-body-enter-from, .step-body-leave-to { opacity: 0; }

.step-section { display: flex; flex-direction: column; gap: 5px; }
.section-label {
  font-family: var(--font-display);
  font-size: 0.62em;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-faint);
}
.section-content { display: flex; flex-direction: column; gap: 3px; }

/* ── KV rows ── */
.kv-row { display: flex; gap: 8px; align-items: flex-start; flex-wrap: wrap; }
.kv-key {
  font-family: var(--font-mono);
  font-size: 0.68em;
  color: var(--gold);
  min-width: 90px;
  flex-shrink: 0;
}
.kv-val {
  font-family: var(--font-mono);
  font-size: 0.68em;
  color: var(--text-muted);
  flex: 1;
  word-break: break-word;
  white-space: pre-wrap;
}

/* ── Translation output ── */
.translation-out {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 7px 10px;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: 4px;
}
.translation-label {
  font-family: var(--font-display);
  font-size: 0.62em;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--text-faint);
}
.translation-text {
  font-family: var(--font-mono);
  font-size: 0.72em;
  color: var(--accent);
  font-style: italic;
  word-break: break-word;
}

/* ── Pills ── */
.pill-list { display: flex; flex-wrap: wrap; gap: 5px; }
.pill {
  background: var(--bg-card);
  border: 1px solid var(--accent-dim);
  border-radius: 20px;
  padding: 2px 9px;
  font-size: 0.65em;
  color: var(--accent);
  font-family: var(--font-display);
  letter-spacing: 0.06em;
}
.pill.keyword {
  border-color: var(--gold);
  color: var(--gold);
}

/* ── Chunk cards ── */
.chunks-preview { display: flex; flex-direction: column; gap: 6px; }
.chunks-stat {
  font-size: 0.68em;
  color: var(--text-muted);
  font-family: var(--font-mono);
  margin-bottom: 2px;
}
.chunk-card {
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 8px;
  background: var(--bg-input);
}
.chunk-meta { display: flex; gap: 5px; margin-bottom: 5px; flex-wrap: wrap; }
.chunk-badge {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 1px 7px;
  font-size: 0.62em;
  color: var(--accent);
  font-family: var(--font-display);
  letter-spacing: 0.04em;
}
.chunk-badge.dim { color: var(--text-faint); }
.chunk-preview-text {
  font-family: var(--font-mono);
  font-size: 0.68em;
  color: var(--text-muted);
  white-space: pre-wrap;
  word-break: break-word;
  margin: 0;
  line-height: 1.5;
  overflow-y: auto;
}

/* ── Pulse dot ── */
.pulse-dot {
  width: 6px; height: 6px;
  background: var(--accent);
  border-radius: 50%;
  animation: pulse 1.2s infinite;
  display: inline-block;
}
@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.3; transform: scale(0.7); }
}
</style>

