<script setup>
import { computed } from 'vue'
import { usePage, state, meetingLabels, stamp } from '../api'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
const { data, loading, error } = usePage()
const canSubmit = computed(() => data.value && state.user.role === 'student' && data.value.meeting.status === 'published' && data.value.people.some(p => p.user_id === state.user.id))
</script>
<template>
  <PageState :loading="loading" :error="error" />
  <template v-if="data"><div class="page-heading"><div><h1>{{ data.meeting.title }}</h1><p class="muted">{{ stamp(data.meeting.start_at) }}—{{ data.meeting.end_at.slice(11,16) }} · {{ data.meeting.location }}</p></div><span class="badge" :class="data.meeting.status">{{ meetingLabels[data.meeting.status] }}</span></div>
    <div class="heading-actions spaced"><router-link class="button secondary" :to="`/meetings/${data.meeting.id}/affairs`">会务、请假与归档</router-link><router-link v-if="data.meeting.status==='collecting' || data.meeting.schedule_source==='scheduled'" class="button secondary" :to="`/meetings/${data.meeting.id}/schedule`">空闲填写与排期</router-link></div>
    <div class="meeting-meta spaced">{{ data.meeting.schedule_source === 'manual' ? '人工协调确认' : '算法推荐' }} · 本场负责人：{{ data.meeting.organizer_name }}</div>
    <div class="dashboard-grid"><section class="card"><div class="section-heading"><h2>本场汇报</h2><router-link v-if="canSubmit" class="button small" :to="`/meetings/${data.meeting.id}/report`">{{ data.own ? '修改我的汇报' : '提交我的汇报' }}</router-link></div>
      <p v-if="['ended','archived'].includes(data.meeting.status)" class="hint">本场材料已锁定。老师仍可补充点评和派发事项。</p>
      <article v-for="r in data.reports" :key="r.id" class="list-item"><div><h3>{{ r.title }}</h3><p class="muted">{{ r.author_name }} · {{ stamp(r.updated_at) }}</p></div><div class="badges"><span class="badge">{{ r.shared ? '组内共享' : '本人和老师可见' }}</span><router-link v-if="r.can_read" class="text-link" :to="`/reports/${r.id}`">查看 →</router-link></div></article><div v-if="!data.reports.length" class="empty">还没有人提交汇报。</div>
      <h2 class="spaced">材料清单</h2><div v-for="m in data.materials" :key="m.user_id" class="list-item"><span>{{ m.name }}<small v-if="m.ppt_required" class="muted"> · 要求 PPT</small></span><span class="badge" :class="m.missing.length ? 'warning' : 'done'">{{ m.missing.length ? '缺失：' + m.missing.join('、') : '已齐全' }}</span></div><p v-if="!data.materials.length" class="muted">本场没有预设汇报人。</p>
    </section><aside class="card"><h2>组内参会成员</h2><div v-for="p in data.people" :key="p.user_id" class="list-item"><span>{{ p.name }} <small class="muted">{{ p.role === 'teacher' ? '老师' : '学生' }}</small></span><div class="badges"><span v-if="p.required" class="badge">必到</span><span v-if="p.reporter" class="badge">汇报人</span></div></div>
      <div v-if="data.guests.length" class="spaced"><h2>校外专家</h2><div v-for="guest in data.guests" :key="guest.id" class="list-item"><div><strong>{{ guest.name }}</strong><p class="muted">{{ guest.affiliation || '单位未填写' }}</p></div><span class="badge">本场参会</span></div><p class="muted">专家材料分享与参会时间由组织者线下确认。</p></div>
      <div v-if="data.can_manage && data.meeting.status === 'published'" class="spaced"><h2>会后操作</h2><BusinessForm :action="`/meetings/${data.meeting.id}/end`" confirm="确认本场已结束？已提交的汇报和 PPT 将锁定。"><button class="button secondary full">标记组会已结束</button></BusinessForm></div>
    </aside></div>
  </template>
</template>
