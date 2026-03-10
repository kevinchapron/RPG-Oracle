<template>
  <div class="app-layout">
    <Sidebar />
    <main class="main-area">
      <ChatView :thread="activeThread" />
    </main>
  </div>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import Sidebar from './components/Sidebar.vue'
import ChatView from './components/ChatView.vue'
import { useThreads } from './composables/useThreads'

const { activeThread, loadThreads } = useThreads()
onMounted(() => loadThreads())
</script>

<style scoped>
.app-layout {
  display: flex;
  height: 100vh;
  overflow: hidden;
  background: var(--bg-deep);
}

.main-area {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-width: 0;
}
</style>

