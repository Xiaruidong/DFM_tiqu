<template>
  <el-config-provider :locale="locale">
    <div id="app">
      <!-- 顶部导航 -->
      <el-menu
        mode="horizontal"
        :default-active="activeMenu"
        router
        class="top-nav"
      >
        <div class="nav-brand">
          <el-icon><Document /></el-icon>
          <span>工程图纸信息提取系统</span>
        </div>
        <el-menu-item index="/extraction">
          <el-icon><MagicStick /></el-icon>
          <span>信息提取</span>
        </el-menu-item>
        <el-menu-item index="/callouts">
        符号级高精度提取
      </el-menu-item>
      <el-menu-item index="/history">
          <el-icon><Clock /></el-icon>
          <span>历史任务</span>
        </el-menu-item>
      </el-menu>

      <router-view />
    </div>
  </el-config-provider>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import { Document, MagicStick, Clock } from '@element-plus/icons-vue'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'

const locale = ref(zhCn)
const route = useRoute()

const activeMenu = computed(() => route.path)
</script>

<style>
/* 顶部导航 */
.top-nav {
  padding: 0 24px;

  .nav-brand {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 600;
    font-size: 16px;
    color: #2c3e50;
    margin-right: 32px;
    height: 100%;
  }
}
</style>

<style>
/* 全局样式 */
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Roboto', 'Oxygen',
    'Ubuntu', 'Cantarell', 'Fira Sans', 'Droid Sans', 'Helvetica Neue',
    sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

#app {
  min-height: 100vh;
}

/* 滚动条样式 */
::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}

::-webkit-scrollbar-track {
  background: #f1f1f1;
}

::-webkit-scrollbar-thumb {
  background: #888;
  border-radius: 4px;
}

::-webkit-scrollbar-thumb:hover {
  background: #555;
}
</style>