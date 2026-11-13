<script setup>
import { watchEffect } from 'vue'
import { useRoute } from 'vue-router'
import { state,roleLabel } from './api'
import BusinessForm from './components/BusinessForm.vue'
import FlashMessages from './components/FlashMessages.vue'
const route = useRoute()
watchEffect(() => { document.body.className = state.user ? 'app-page' : 'auth-page' })
const active = path => path === '/meetings' ? route.path.startsWith('/meetings') || route.path.startsWith('/reports') : path === '/tasks' ? route.path.startsWith('/tasks') : route.path === path
</script>
<template>
  <header v-if="state.user" class="topbar"><div class="topbar-inner">
    <router-link class="brand" to="/"><img class="university-logo" :src="'/static/images/gzu-logo-white.png'" alt="贵州大学" width="182" height="50"><span class="system-name">组会管理系统</span></router-link>
    <div class="account"><span class="account-role">{{ roleLabel(state.user) }}</span><span>{{ state.user.name }}</span><router-link class="text-button" to="/account/password">修改密码</router-link><BusinessForm action="/logout"><button class="text-button">退出登录</button></BusinessForm></div>
  </div></header>
  <aside v-if="state.user" class="sidebar"><nav aria-label="主导航">
    <router-link v-for="[path,label] in [['/','工作概览'],['/meetings','组会安排'],['/tasks','跟进事项'],['/history','历史回查']]" :key="path" :to="path" :class="{active:active(path)}">{{ label }}</router-link>

    <router-link v-if="state.user.is_student_mentor || (state.user.role==='teacher' && state.user.mentor_type==='assistant')" to="/advisees" :class="{active:active('/advisees')}">指导学生</router-link>
    <router-link v-if="state.user.role === 'teacher'" to="/students" :class="{active:active('/students')}">学生管理</router-link>
  </nav></aside>
  <main class="container"><FlashMessages v-if="state.user"/><router-view :key="route.path" /></main>
</template>
