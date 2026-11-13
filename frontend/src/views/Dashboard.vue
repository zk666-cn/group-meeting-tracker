<script setup>
import { computed } from 'vue'
import { usePage, state, meetingLabels, overdue } from '../api'
import TaskBadges from '../components/TaskBadges.vue'
import PageState from '../components/PageState.vue'
const props = defineProps({section: {type:String, default:'overview'}})
const { data, loading, error } = usePage()
const headings = {overview:'工作概览', meetings:'组会安排', tasks:'跟进事项'}
const stats = computed(() => data.value ? [
  ['已发布组会',data.value.meetings.filter(m => m.status === 'published').length,'场'],
  [state.user.role === 'teacher' ? '待处理事项' : '我的待处理',data.value.tasks.filter(t => !['done','review'].includes(t.status)).length,'项'],
  [state.user.role === 'teacher' ? '待验收事项' : '我的待验收',data.value.tasks.filter(t => t.status === 'review').length,'项'],
  ['逾期未完成',data.value.tasks.filter(overdue).length,'项']
] : [])
</script>
<template>
  <PageState :loading="loading" :error="error" />
  <template v-if="data"><div class="page-heading"><h1>{{ headings[section] }}</h1><div class="heading-actions"><span class="current-date">{{ state.today }}</span><router-link v-if="section === 'meetings' && (state.user.role === 'teacher' || state.user.is_organizer || state.user.is_student_mentor)" class="button" to="/meetings/new">发布组会</router-link><router-link v-if="section === 'meetings' && (state.user.role === 'teacher' || state.user.is_organizer || state.user.is_student_mentor)" class="button secondary" to="/meetings/collect">发起排期</router-link></div></div>
    <div v-if="section === 'overview'" class="stats-grid"><div v-for="[label,count,unit] in stats" :key="label" class="stat"><span>{{ label }}</span><strong>{{ count }}<small>{{ unit }}</small></strong></div></div>
    <section v-if="section === 'meetings'" id="meetings" class="card data-panel"><div class="section-heading"><div class="section-title"><h2>组会安排</h2><span class="record-count">{{ data.meetings.length }} 条记录</span></div></div>
      <div class="table-wrap"><table class="data-table"><thead><tr><th>组会名称</th><th>会议时间</th><th>地点</th><th>负责人</th><th>状态</th><th class="align-right">操作</th></tr></thead><tbody>
        <tr v-for="m in data.meetings" :key="m.id"><td class="title-cell"><router-link :to="`/meetings/${m.id}`">{{ m.title }}</router-link><small>{{ m.schedule_source === 'manual' ? '人工协调确认' : '算法推荐' }}</small></td><td class="date-cell">{{ m.start_at.slice(0,10) }}<small>{{ m.start_at.slice(11,16) }}—{{ m.end_at.slice(11,16) }}</small></td><td>{{ m.location }}<small>{{ m.invited_count }} 位组内参会成员</small></td><td>{{ m.organizer_name }}</td><td><span class="badge" :class="m.status">{{ meetingLabels[m.status] }}</span></td><td class="align-right"><router-link class="text-link" :to="`/meetings/${m.id}`">{{ state.user.role === 'teacher' ? '查看学生汇报' : m.status === 'published' ? '查看 / 提交汇报' : '查看记录' }}</router-link></td></tr>
        <tr v-if="!data.meetings.length"><td colspan="6" class="empty">暂无组会记录。</td></tr>
      </tbody></table></div></section>
    <section v-if="section === 'tasks'" id="followups" class="card data-panel"><div class="section-heading"><div class="section-title"><h2>{{ state.user.role === 'teacher' ? '课题组跟进事项' : '我的跟进事项' }}</h2><span class="record-count">{{ data.tasks.length }} 条记录</span></div><router-link class="text-link" to="/history">历史回查</router-link></div>
      <div class="table-wrap"><table class="data-table"><thead><tr><th>事项名称</th><th>来源组会</th><th v-if="state.user.role === 'teacher'">负责人</th><th>截止日期</th><th>处理状态</th><th class="align-right">操作</th></tr></thead><tbody>
        <tr v-for="t in data.tasks" :key="t.id"><td class="title-cell"><router-link :to="`/tasks/${t.id}`">{{ t.title }}</router-link></td><td>{{ t.meeting_title }}</td><td v-if="state.user.role === 'teacher'">{{ t.owner_name }}</td><td :class="{'deadline-alert':overdue(t)}">{{ t.due_date }}</td><td><TaskBadges :task="t" /></td><td class="align-right"><router-link class="text-link" :to="`/tasks/${t.id}`">{{ state.user.role === 'teacher' && t.status === 'review' ? '验收结果' : '查看详情' }}</router-link></td></tr>
        <tr v-if="!data.tasks.length"><td colspan="6" class="empty">暂无跟进事项。</td></tr>
      </tbody></table></div></section>
    <div v-if="section === 'overview'" class="dashboard-grid">
      <section class="card"><div class="section-heading"><h2>近期组会</h2><router-link class="text-link" to="/meetings">全部组会 →</router-link></div>
        <article v-for="m in data.meetings.filter(m => m.status === 'published').slice(0,1)" :key="m.id"><h2>{{ m.title }}</h2><p class="muted">{{ m.start_at.slice(0,10) }} {{ m.start_at.slice(11,16) }}—{{ m.end_at.slice(11,16) }}</p><p>{{ m.location }}</p><router-link class="button secondary spaced" :to="`/meetings/${m.id}`">查看组会</router-link></article><p v-if="!data.meetings.some(m => m.status === 'published')" class="empty">暂无待举行组会。</p>
      </section>
      <section class="card"><div class="section-heading"><h2>待办提醒</h2><router-link class="text-link" to="/tasks">全部事项 →</router-link></div><router-link v-for="t in data.tasks.filter(t => t.status !== 'done').slice(0,3)" :key="t.id" :to="`/tasks/${t.id}`" class="task-row"><div><h3>{{ t.title }}</h3><small>截止 {{ t.due_date }}</small></div><TaskBadges :task="t" /></router-link><p v-if="!data.tasks.some(t => t.status !== 'done')" class="empty">暂无待办事项。</p></section>
    </div>
  </template>
</template>
