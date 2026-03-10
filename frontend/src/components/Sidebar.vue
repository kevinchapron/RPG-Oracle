<template>
  <div class="sidebar">
    <!-- Brand -->
    <div class="brand">
      <span class="brand-sigil">✦</span>
      <div class="brand-text">
        <span class="brand-title">Masks of Nyarlathotep</span>
        <span class="brand-sub">Keeper's Oracle</span>
      </div>
    </div>

    <!-- Chapter filter for new thread -->
    <ChapterSelector v-model="newChapter" />

    <!-- New thread button -->
    <div class="new-thread-wrap">
      <button class="new-thread-btn" @click="handleNew">
        + New Session
      </button>
    </div>

    <!-- Thread list -->
    <div class="thread-list">
      <div
        v-for="thread in threads"
        :key="thread.id"
        class="thread-item"
        :class="{ active: thread.id === activeThreadId }"
        @click="selectThread(thread.id)"
      >
        <div class="thread-info">
          <span class="thread-label">{{ thread.label }}</span>
          <span class="thread-meta">
            {{ thread.messages.length }} msg ·
            {{ formatDate(thread.createdAt) }}
          </span>
        </div>
        <button
          class="delete-btn"
          @click.stop="deleteThread(thread.id)"
          title="Delete session"
        >✕</button>
      </div>

      <div v-if="!threads.length" class="no-threads">
        No sessions yet.
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import ChapterSelector from './ChapterSelector.vue'
import { useThreads } from '../composables/useThreads'
import type { Chapter } from '../types'

const { threads, activeThreadId, createThread, selectThread, deleteThread } = useThreads()

const newChapter = ref<Chapter>('global')

function handleNew() {
  createThread(newChapter.value)
}

function formatDate(d: Date): string {
  return d.toLocaleDateString([], { month: 'short', day: 'numeric' })
}
</script>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  height: 100%;
  width: 240px;
  min-width: 240px;
  background: var(--bg-surface);
  border-right: 1px solid var(--border);
  overflow: hidden;
}

/* ── Brand ── */
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 16px 12px 12px;
  border-bottom: 1px solid var(--border);
}

.brand-sigil {
  font-size: 1.6em;
  color: var(--accent);
  flex-shrink: 0;
  animation: slow-spin 30s linear infinite;
}
@keyframes slow-spin { to { transform: rotate(360deg); } }

.brand-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.brand-title {
  font-family: var(--font-display);
  font-size: 0.72em;
  letter-spacing: 0.06em;
  color: var(--gold);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.brand-sub {
  font-size: 0.68em;
  color: var(--text-muted);
  letter-spacing: 0.08em;
  font-family: var(--font-display);
  text-transform: uppercase;
}

/* ── New thread ── */
.new-thread-wrap {
  padding: 10px;
  border-bottom: 1px solid var(--border);
}

.new-thread-btn {
  width: 100%;
  background: var(--accent-dim);
  border: 1px solid var(--accent);
  border-radius: var(--radius-sm);
  color: var(--text-primary);
  cursor: pointer;
  font-family: var(--font-display);
  font-size: 0.78em;
  letter-spacing: 0.08em;
  padding: 7px 10px;
  text-align: center;
  transition: background var(--transition), box-shadow var(--transition);
}

.new-thread-btn:hover {
  background: var(--accent);
  box-shadow: var(--shadow-glow);
}

/* ── Thread list ── */
.thread-list {
  flex: 1;
  overflow-y: auto;
  padding: 6px 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.thread-item {
  display: flex;
  align-items: center;
  gap: 6px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  padding: 7px 8px;
  transition: background var(--transition);
}

.thread-item:hover { background: var(--bg-hover); }
.thread-item.active { background: var(--accent-glow); border: 1px solid var(--border-accent); }

.thread-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.thread-label {
  font-size: 0.82em;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-family: var(--font-body);
}

.thread-meta {
  font-size: 0.67em;
  color: var(--text-faint);
  font-family: var(--font-mono);
}

.delete-btn {
  background: transparent;
  border: none;
  color: var(--text-faint);
  cursor: pointer;
  font-size: 0.75em;
  padding: 2px 4px;
  border-radius: var(--radius-sm);
  flex-shrink: 0;
  transition: color var(--transition), background var(--transition);
}

.delete-btn:hover {
  color: #e8a0a0;
  background: var(--red-dim);
}

.no-threads {
  color: var(--text-faint);
  font-size: 0.8em;
  padding: 16px 10px;
  text-align: center;
  font-style: italic;
}
</style>

