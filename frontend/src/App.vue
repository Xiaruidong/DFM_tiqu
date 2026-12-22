<template>
  <el-config-provider :locale="locale">
    <div class="app-root">
      <h1 class="app-title">工程图纸信息提取系统</h1>
      <div class="mat-tabs">
        <router-link
          to="/extraction"
          class="mat-tab"
          :class="{ active: activeMenu === '/extraction' || activeMenu === '/' }"
        >
          信息提取
        </router-link>
        <router-link
          to="/callouts"
          class="mat-tab"
          :class="{ active: activeMenu === '/callouts' }"
        >
          符号级高精度提取
        </router-link>
        <router-link
          to="/history"
          class="mat-tab"
          :class="{ active: activeMenu === '/history' }"
        >
          历史任务
        </router-link>
      </div>
      <router-view />
    </div>
  </el-config-provider>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'

const locale = ref(zhCn)
const route = useRoute()

const activeMenu = computed(() => route.path)
</script>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

body {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  background: #f5f7fa;
  color: #3b506e;
  font-size: 14px;
  line-height: 22px;
}

::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}

::-webkit-scrollbar-track {
  background: #f5f7fa;
}

::-webkit-scrollbar-thumb {
  background: #b9c7d8;
  border-radius: 4px;
}

::-webkit-scrollbar-thumb:hover {
  background: #8998ad;
}
</style>
