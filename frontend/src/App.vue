<script setup>
import { watchEffect } from 'vue'
import { useRoute } from 'vue-router'
import { state } from './api'
import BusinessForm from './components/BusinessForm.vue'
const route = useRoute()
watchEffect(() => { document.body.className = state.user ? 'app-page' : 'auth-page' })
const active = path => path === '/meetings' ? route.path.startsWith('/meetings') || route.path.startsWith('/reports') : path === '/tasks' ? route.path.startsWith('/tasks') : route.path === path
</script>
<template>
  <header v-if="state.user" class="topbar"><div class="topbar-inner">
    <router-link class="brand" to="/"><img class="university-logo" :src="'/static/images/gzu-logo-white.png'" alt="贵州大学" width="182" height="50"><span class="system-name">组会管理系统</span></router-link>
    <div class="account"><span class="account-role">{{ state.user.role === 'teacher' ? '教师' : state.user.is_organizer ? '学生组织者' : '学生' }}</span><span>{{ state.user.name }}</span><BusinessForm action="/logout"><button class="text-button">退出登录</button></BusinessForm></div>
  </div></header>
  <aside v-if="state.user" class="sidebar"><nav aria-label="主导航">
    <router-link v-for="[path,label] in [['/','工作概览'],['/meetings','组会安排'],['/tasks','跟进事项'],['/history','历史回查']]" :key="path" :to="path" :class="{active:active(path)}">{{ label }}</router-link>

    <router-link v-if="state.user.role === 'teacher'" to="/students" :class="{active:active('/students')}">学生管理</router-link>
  </nav></aside>
  <main class="container"><div v-if="state.simulation" class="notice simulation-notice">模拟测试 · {{state.simulation.channel}} · 独立数据 <a class="text-link" :href="state.simulation.console_url" target="_blank" rel="noopener">测试控制台 / 从零重置</a></div><div v-for="([category,message],i) in state.messages" :key="i" class="notice" :class="category" role="status">{{ message }}</div><router-view :key="route.path" /></main>
</template>
