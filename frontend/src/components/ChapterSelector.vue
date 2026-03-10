<template>
  <div class="chapter-selector">
    <span class="label">Chapter</span>
    <div class="pills">
      <button
        v-for="ch in CHAPTERS"
        :key="ch.value"
        class="pill"
        :class="{ active: modelValue === ch.value }"
        @click="$emit('update:modelValue', ch.value)"
        :title="ch.label"
      >
        <span class="icon">{{ ch.icon }}</span>
        <span class="text">{{ ch.label }}</span>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { CHAPTERS } from '../types'
import type { Chapter } from '../types'

defineProps<{ modelValue: Chapter }>()
defineEmits<{ (e: 'update:modelValue', v: Chapter): void }>()
</script>

<style scoped>
.chapter-selector {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 10px;
  border-bottom: 1px solid var(--border);
}

.label {
  font-family: var(--font-display);
  font-size: 0.7em;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--text-muted);
}

.pills {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.pill {
  display: flex;
  align-items: center;
  gap: 8px;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  color: var(--text-muted);
  cursor: pointer;
  font-family: var(--font-body);
  font-size: 0.95em;
  padding: 5px 8px;
  text-align: left;
  transition: background var(--transition), color var(--transition), border-color var(--transition);
}

.pill:hover {
  background: var(--bg-hover);
  color: var(--text-primary);
  border-color: var(--border);
}

.pill.active {
  background: var(--accent-glow);
  border-color: var(--accent-dim);
  color: var(--text-primary);
}

.icon { font-size: 1em; }
.text { font-size: 0.9em; }
</style>

