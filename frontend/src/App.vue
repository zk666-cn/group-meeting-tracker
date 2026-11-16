<script setup>
import { watchEffect, watch, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { state,roleLabel,request } from './api'
import BusinessForm from './components/BusinessForm.vue'
import FlashMessages from './components/FlashMessages.vue'
import UiIcon from './components/UiIcon.vue'
const route = useRoute()
async function refreshNotifications() {
  if (!state.user || document.hidden) { if(!state.user)state.unread=0;return }
  try { const body=await request('/api/notifications/count');state.unread=body.unread } catch {}
}
watch(()=>[route.fullPath,state.revision,state.user?.id],refreshNotifications,{immediate:true})
let timer
onMounted(()=>{timer=setInterval(refreshNotifications,60000);window.addEventListener('focus',refreshNotifications)})
onUnmounted(()=>{clearInterval(timer);window.removeEventListener('focus',refreshNotifications)})
watchEffect(() => { document.body.className = state.user ? 'app-page' : 'auth-page' })
const active = path => path === '/meetings' ? route.path.startsWith('/meetings') || route.path.startsWith('/reports') : path === '/mentors' ? route.path.startsWith('/mentors') || route.path==='/join-settings' : path === '/tasks' ? route.path.startsWith('/tasks') : route.path === path
</script>
<template>
  <header v-if="state.user" class="topbar"><div class="topbar-inner">
    <router-link class="brand" to="/"><img class="university-logo" :src="'/static/images/gzu-logo-white.png'" alt="贵州大学" width="182" height="50"><span class="system-name">组会管理系统</span></router-link>
    <div class="account"><span class="account-role">{{ roleLabel(state.user) }}</span><span>{{ state.user.name }}</span><router-link class="text-button notification-link" to="/notifications" :aria-label="state.unread ? `通知，${state.unread}条未读` : '通知'"><UiIcon name="bell" :size="18"/><span>通知</span><span v-if="state.unread" class="notification-count">{{state.unread>99?'99+':state.unread}}</span></router-link><a v-if="state.simulation?.login_url" class="text-button" :href="state.simulation.login_url" target="_blank" rel="noopener">登录其他账号</a><router-link class="text-button" to="/account/password">修改密码</router-link><BusinessForm action="/logout"><button class="text-button">退出登录</button></BusinessForm></div>
  </div></header>
  <aside v-if="state.user" class="sidebar"><nav aria-label="主导航">
    <router-link v-for="[path,label,icon] in [['/','工作概览','overview'],['/meetings','组会安排','meeting'],['/tasks','跟进事项','tasks'],['/history','历史回查','history'],['/busy','我的日程','meeting']]" :key="path" :to="path" :class="{active:active(path)}"><UiIcon :name="icon"/><span>{{ label }}</span></router-link>

    <router-link v-if="state.user.role==='student'" to="/research" :class="{active:active('/research')}"><UiIcon name="tasks"/><span>我的科研成果</span></router-link>
    <router-link v-if="state.user.is_student_mentor || (state.user.role==='teacher' && state.user.mentor_type==='assistant')" to="/advisees" :class="{active:active('/advisees')}"><UiIcon name="mentors"/><span>指导学生</span></router-link>
    <router-link v-if="state.user.role==='teacher'" to="/mentors" :class="{active:active('/mentors')}"><UiIcon name="mentors"/><span>组内导师</span></router-link>
    <router-link v-if="state.user.role === 'teacher' && state.user.mentor_type==='primary'" to="/students" :class="{active:active('/students')}"><UiIcon name="students"/><span>学生管理</span></router-link>
  </nav></aside>
  <main class="container"><FlashMessages v-if="state.user"/><router-view :key="route.path" /></main>
</template>

<style scoped>.notification-link{display:inline-flex;align-items:center;gap:5px}.notification-count{display:inline-block;min-width:17px;padding:0 4px;border-radius:9px;background:#fff;color:#75191d;text-align:center;font-size:11px;line-height:17px;font-weight:600}</style>
