<script setup>
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { usePage, state, meetingLabels } from '../api'
import PageState from '../components/PageState.vue'
import TaskBadges from '../components/TaskBadges.vue'
import LiteratureList from '../components/LiteratureList.vue'
const literatureMeeting=ref('')
const { data, loading, error } = usePage(), selected = ref(''), router = useRouter()
watch(data, value => { if (value) selected.value = value.selected })
</script>
<template>
  <PageState :loading="loading" :error="error" />
  <template v-if="data"><div class="page-heading"><h1>历史回查</h1><form v-if="data.can_choose_students" class="filter-form" @submit.prevent="router.push('/history?student=' + selected)"><label for="student">查看学生</label><select id="student" v-model="selected" name="student"><option v-for="s in data.students" :key="s.id" :value="s.id">{{ s.name }}</option></select><button class="button secondary small">查看</button></form></div>
    <p v-if="data.guidance_view" class="notice">当前查看指导学生的汇报与文献；正式点评和事项结果仅本人及教师可见。</p><div class="dashboard-grid"><section class="card"><h2>历次汇报</h2><router-link v-for="r in data.reports" :key="r.id" class="history-row" :to="`/reports/${r.id}`"><div class="date-chip"><strong>{{ r.start_at.slice(8,10) }}</strong><small>{{ r.start_at.slice(0,7) }}</small></div><div><span class="muted">{{ r.meeting_title }}</span><h3>{{ r.title }}</h3><small><template v-if="!data.guidance_view">{{ r.comment_count }} 条点评 · </template>{{ meetingLabels[r.status] }}</small></div><span class="arrow">→</span></router-link><p v-if="!data.reports.length" class="empty">还没有汇报记录。</p></section>
      <section class="card"><h2>跟进事项与结果</h2><router-link v-for="t in data.tasks" :key="t.id" class="task-row" :to="`/tasks/${t.id}`"><div><h3>{{ t.title }}</h3><p class="muted">{{ t.meeting_title }}</p><small>截止 {{ t.due_date }}</small></div><TaskBadges :task="t" /></router-link><p v-if="!data.tasks.length" class="empty">还没有跟进事项。</p></section>
    </div>
    <section class="card spaced"><h2>关联文献与阅读历史</h2><label>按组会筛选<select v-model="literatureMeeting"><option value="">全部组会</option><option v-for="r in data.reports" :key="r.meeting_id" :value="String(r.meeting_id)">{{r.meeting_title}}</option></select></label><LiteratureList :rows="data.literature.filter(l=>!literatureMeeting || String(l.meeting_id)===literatureMeeting)" history/></section>
  </template>
</template>
