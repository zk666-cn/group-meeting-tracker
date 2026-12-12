<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { usePage, request, state, stamp, taskLabels, overdue, matchesDirection,meetingTypeLabel } from '../api'
import TaskBadges from '../components/TaskBadges.vue'
import BusinessForm from '../components/BusinessForm.vue'
import PageState from '../components/PageState.vue'
import Pagination from '../components/Pagination.vue'
import MeetingCalendar from '../components/MeetingCalendar.vue'
import TeacherOverview from '../components/TeacherOverview.vue'
const props = defineProps({section: {type:String, default:'overview'}})
const { data, loading, error } = usePage()
const deleteDialog = ref(null), deleteTarget = ref(null), deletePreview = ref(null), deleteError = ref('')
let previewRequest = 0
async function previewDeletion(meeting) {
  const version = ++previewRequest
  deleteTarget.value = meeting
  deletePreview.value = null
  deleteError.value = ''
  await nextTick()
  if (version !== previewRequest || !deleteDialog.value) return
  deleteDialog.value.showModal()
  try {
    const preview = await request(`/api/meetings/${meeting.id}/delete-preview`)
    if (version === previewRequest) deletePreview.value = preview
  } catch (error) {
    if (version === previewRequest) deleteError.value = error.message
  }
}
function closeDeletion() {
  previewRequest++
  deleteTarget.value = null
  deletePreview.value = null
  deleteError.value = ''
}
watch(() => state.revision, closeDeletion)
function cancelDeletion(event) {
  if (state.pending) event.preventDefault()
}
const page=ref(1), pageSize=ref(10)
const direction=ref(state.user.direction_id||'')
const filteredRows=computed(()=>(data.value?.[props.section==='tasks'?'tasks':'meetings']||[]).filter(r=>!direction.value||(direction.value==='none'?r.meeting_type==='cross':direction.value==='all'?r.meeting_type==='all':matchesDirection(r,direction.value))))
watch(direction,()=>{page.value=1})
const currentTime = ref(Date.now())
watch(() => props.section, (section, _, onCleanup) => {
  if (section === 'tasks') return
  const updateClock = () => { currentTime.value = Date.now() }
  updateClock()
  const timer = window.setInterval(updateClock, 5000)
  onCleanup(() => window.clearInterval(timer))
}, { immediate: true })

// Meeting timestamps are sent as local times in the system's UTC+8 timezone.
const meetingTime = value => Date.parse(`${value}+08:00`)
const byStartTime = (a, b) => a.start_at.localeCompare(b.start_at) || b.id - a.id
const statusFilter = ref('all')
const groupLabels = { live:'进行中', collecting:'待排期', published:'已发布', closing:'待归档', archived:'已归档', draft:'草稿', cancelled:'已取消' }
function meetingGroup(m) {
  if (m.status === 'ended') return 'closing'
  if (m.status !== 'published') return m.status
  if (meetingTime(m.start_at) > currentTime.value) return 'published'
  return meetingTime(m.end_at) > currentTime.value ? 'live' : 'closing'
}
const groups = computed(() => {
  const lists = Object.fromEntries(Object.keys(groupLabels).map(key => [key, []]))
  if (props.section === 'meetings') {
    for (const m of filteredRows.value) lists[meetingGroup(m)].push(m)
    lists.published.sort(byStartTime)
    lists.collecting.sort(byStartTime)
  }
  return lists
})
const tabs = computed(() => [
  {key:'all', label:'全部', count:filteredRows.value.length},
  ...Object.entries(groupLabels)
    .filter(([key]) => !['draft','cancelled','closing'].includes(key) || groups.value[key].length || statusFilter.value===key)
    .map(([key,label]) => ({key,label,count:groups.value[key].length}))
])
const taskFilter = ref('all')
const taskFilters = { all:'全部', ...taskLabels, overdue:'已逾期' }
const taskGroups = computed(() => {
  const lists = Object.fromEntries(Object.keys(taskFilters).map(key => [key, []]))
  lists.all = filteredRows.value
  for (const task of filteredRows.value) {
    lists[task.status].push(task)
    // 逾期是独立标记，同一条事项在全部列表中仍只出现一次。
    if (overdue(task)) lists.overdue.push(task)
  }
  return lists
})
const records = computed(() => {
  if (props.section === 'tasks') return taskGroups.value[taskFilter.value]
  if (props.section !== 'meetings') return filteredRows.value
  return statusFilter.value === 'all' ? Object.values(groups.value).flat() : groups.value[statusFilter.value]
})
watch([statusFilter,taskFilter], () => {page.value=1})
function rowStatus(m) {
  if (meetingGroup(m) === 'closing') return m.status==='ended' ? '待归档' : '待确认结束'
  return groupLabels[meetingGroup(m)]
}
function meetingAction(m) {
  const path = '/meetings/' + m.id
  const group = meetingGroup(m)
  if (group==='collecting' && (canOpenAffairs(m) || m.is_invited))
    return {to:path+'/schedule', label:'查看排期'}
  if (group==='live' && canOpenAffairs(m)) return {to:path+'/affairs', label:'进入会务'}
  if (group==='closing' && canOpenAffairs(m) && (state.user.role==='teacher'||state.user.id===m.organizer_id))
    return m.status==='ended' ? {to:path+'/affairs', label:'核对归档'} : {to:path, label:'确认结束'}
  return {to:path, label:['live','published'].includes(group) && state.user.role==='student' && m.is_invited ? '查看 / 提交汇报' : '查看详情'}
}
const visibleRecords=computed(()=>records.value.slice((page.value-1)*pageSize.value,page.value*pageSize.value))
watch(()=>props.section,()=>{page.value=1})
watch(()=>records.value.length,n=>{page.value=Math.min(page.value,Math.max(1,Math.ceil(n/pageSize.value)))})
const publishedMeetings = computed(() => (data.value?.meetings || []).filter(meeting => meeting.status === 'published'))
function canOpenAffairs(meeting) {
  const user = state.user
  return user.role === 'teacher'
    || (user.can_create_meeting && meeting.organizer_id === user.id)
    || (meeting.is_invited && meeting.recorder_id === user.id && user.account_status === 'active'
      && ['博士', '硕士'].includes(user.study_level))
}
const ongoing = computed(() => publishedMeetings.value
  .filter(meeting => (meeting.is_invited || canOpenAffairs(meeting))
    && meetingTime(meeting.start_at) <= currentTime.value && currentTime.value < meetingTime(meeting.end_at))
  .sort(byStartTime))
const upcoming = computed(() => publishedMeetings.value
  .filter(meeting => meetingTime(meeting.start_at) > currentTime.value
    && (meeting.is_invited || matchesDirection(meeting, state.user.direction_id)))
  .sort(byStartTime))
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
  <template v-if="data"><div class="page-heading"><h1>{{ headings[section] }}</h1><div class="heading-actions"><label v-if="section!=='overview'" class="direction-filter"><select v-model="direction" aria-label="按研究方向筛选"><option value="">全部方向</option><option v-for="d in data.directions" :key="d.id" :value="d.id">{{d.name}}</option><option value="all">全组大组会</option><option value="none">跨方向组会</option></select></label><span class="current-date">{{ state.today }}</span><router-link v-if="section === 'meetings' && state.user.can_create_meeting" class="button" to="/meetings/new">发布组会</router-link><router-link v-if="section === 'meetings' && state.user.can_create_meeting" class="button secondary" to="/meetings/collect">发起排期</router-link></div></div>
    <section v-if="section === 'overview' && ongoing.length" class="card ongoing-meetings" aria-labelledby="ongoing-meetings-title">
      <h2 id="ongoing-meetings-title">进行中的组会</h2>
      <article v-for="meeting in ongoing" :key="meeting.id" class="ongoing-meeting">
        <div>
          <h3><router-link :to="`/meetings/${meeting.id}`">{{ meeting.title }}</router-link></h3>
          <p class="muted">{{ stamp(meeting.start_at) }}–{{ meeting.end_at.slice(11, 16) }} · {{ meeting.location }}</p>
        </div>
        <router-link v-if="canOpenAffairs(meeting)" class="button" :to="`/meetings/${meeting.id}/affairs`">进入会务</router-link>
        <router-link v-else class="button secondary" :to="`/meetings/${meeting.id}`">查看组会</router-link>
      </article>
    </section>
    <div v-if="section === 'overview'" class="stats-grid"><div v-for="[label,count,unit] in stats" :key="label" class="stat"><span>{{ label }}</span><strong>{{ count }}<small>{{ unit }}</small></strong></div></div>
    <section v-if="section === 'meetings'" id="meetings" class="card data-panel">
      <div class="meeting-tabs" role="group" aria-label="按组会状态筛选">
        <button v-for="tab in tabs" :key="tab.key" type="button" :aria-pressed="statusFilter===tab.key" @click="statusFilter=tab.key">
          {{tab.label}} <span>{{tab.count}}</span>
        </button>
      </div>
      <div class="table-wrap"><table class="data-table"><thead><tr><th>组会名称</th><th>会议时间</th><th>地点</th><th>负责人</th><th>状态</th><th class="align-right">操作</th></tr></thead><tbody>
        <tr v-for="m in visibleRecords" :key="m.id"><td class="title-cell"><router-link :to="`/meetings/${m.id}`">{{ m.title }}</router-link><small>{{ m.schedule_source === 'manual' ? '人工协调确认' : '算法推荐' }} · {{meetingTypeLabel(m)}}</small></td><td class="date-cell">{{ m.start_at.slice(0,10) }}<small>{{ m.start_at.slice(11,16) }}—{{ m.end_at.slice(11,16) }}</small></td><td>{{ m.location }}<small>{{ m.invited_count }} 位组内参会成员</small></td><td>{{ m.organizer_name }}</td><td><span class="badge" :class="meetingGroup(m)">{{ rowStatus(m) }}</span></td><td class="align-right"><router-link class="text-link" :to="meetingAction(m).to">{{ meetingAction(m).label }}</router-link><button v-if="data.deletable_meetings?.includes(m.id)" type="button" class="delete-meeting-link" :aria-label="'删除组会 '+m.title" @click="previewDeletion(m)">删除</button></td></tr>
        <tr v-if="!records.length"><td colspan="6" class="empty">{{statusFilter==='all'?'暂无组会记录。':'暂无'+groupLabels[statusFilter]+'的组会。'}}</td></tr>
      </tbody></table></div><Pagination :page="page" :page-size="pageSize" :total="records.length" @page="page=$event" @size="pageSize=$event;page=1"/></section>
    <dialog v-if="section==='meetings'" ref="deleteDialog" class="delete-meeting-dialog" aria-labelledby="delete-meeting-title" @close="closeDeletion" @cancel="cancelDeletion">
      <template v-if="deleteTarget">
        <h2 id="delete-meeting-title">删除测试组会</h2>
        <p><strong>{{ deleteTarget.title }}</strong><br><span class="muted">{{ stamp(deleteTarget.start_at) }} · {{ deleteTarget.location }}</span></p>
        <p v-if="deleteError" class="notice error" role="alert">{{ deleteError }}</p>
        <p v-else-if="!deletePreview" role="status">正在核对关联记录…</p>
        <p v-else-if="deletePreview.blocked" class="notice error" role="alert">其他组会的跟进事项引用了本场汇报，当前不能删除。</p>
        <p v-else>将同时删除本场的 {{ deletePreview.reports }} 份汇报、{{ deletePreview.files }} 个附件、{{ deletePreview.tasks }} 项跟进事项、会务记录及相关通知。删除后无法恢复。</p>
        <div class="delete-meeting-actions">
          <button type="button" class="button secondary" autofocus :disabled="state.pending > 0" @click="deleteDialog.close()">取消</button>
          <BusinessForm v-if="deletePreview && !deletePreview.blocked" :action="`/meetings/${deleteTarget.id}/delete`">
            <input type="hidden" name="confirmation" :value="deletePreview.token">
            <button class="button">确认删除</button>
          </BusinessForm>
        </div>
      </template>
    </dialog>
    <section v-if="section==='meetings'&&data.weekly_templates.length" class="card spaced">
      <h2>固定周会</h2>
      <div v-for="w in data.weekly_templates" :key="w.id" class="list-item">
        <div><strong>{{w.title}}</strong><p class="muted">{{w.next_date}} · {{w.location}} · {{w.owner_name}}</p><p v-if="w.last_error" class="muted">{{w.last_error}}</p></div>
        <BusinessForm :action="`/weekly/${w.id}/status`"><button class="button secondary small" name="action" :value="w.enabled?'pause':'resume'">{{w.enabled?'暂停':'恢复'}}</button></BusinessForm>
      </div>
    </section>
    <section v-if="section === 'tasks'" id="followups" class="card data-panel">
      <div class="meeting-tabs task-tabs" role="group" aria-label="按事项状态筛选">
        <button v-for="(label,key) in taskFilters" :key="key" type="button"
          :aria-pressed="taskFilter===key" @click="taskFilter=key">
          {{label}} <span>{{taskGroups[key].length}}</span>
        </button>
        <router-link class="text-link" to="/history">历史回查</router-link>
      </div>
      <div class="table-wrap"><table class="data-table"><thead><tr><th>事项名称</th><th>来源组会</th><th v-if="state.user.role === 'teacher'">负责人</th><th>截止日期</th><th>处理状态</th><th class="align-right">操作</th></tr></thead><tbody>
        <tr v-for="t in visibleRecords" :key="t.id"><td class="title-cell"><router-link :to="`/tasks/${t.id}`">{{ t.title }}</router-link></td><td>{{ t.meeting_title }}</td><td v-if="state.user.role === 'teacher'">{{ t.owner_name }}</td><td :class="{'deadline-alert':overdue(t)}">{{ t.due_date }}</td><td><TaskBadges :task="t" /></td><td class="align-right"><router-link class="text-link" :to="`/tasks/${t.id}`">{{ state.user.role === 'teacher' && t.status === 'review' ? '验收结果' : '查看详情' }}</router-link></td></tr>
        <tr v-if="!records.length"><td :colspan="state.user.role==='teacher'?6:5" class="empty">{{taskFilter==='all'?'暂无跟进事项。':'暂无'+taskFilters[taskFilter]+'的事项。'}}</td></tr>
      </tbody></table></div><Pagination :page="page" :page-size="pageSize" :total="records.length" @page="page=$event" @size="pageSize=$event;page=1"/></section>
    <div v-if="section==='overview'" class="overview-layout"><MeetingCalendar :meetings="data.meetings"/><div class="overview-panels"><TeacherOverview v-if="data.summary" :summary="data.summary"/>
      <section class="card"><div class="section-heading"><h2>近期组会</h2><router-link class="text-link" to="/meetings">全部组会 →</router-link></div>
        <article v-for="m in upcoming.slice(0,1)" :key="m.id"><h2>{{ m.title }}</h2><p class="muted">{{ m.start_at.slice(0,10) }} {{ m.start_at.slice(11,16) }}—{{ m.end_at.slice(11,16) }}</p><p>{{ m.location }}</p><router-link class="button secondary spaced" :to="`/meetings/${m.id}`">查看组会</router-link></article><p v-if="!upcoming.length" class="empty">暂无待举行组会。</p>
      </section>
      <section class="card"><div class="section-heading"><h2>待办提醒</h2><router-link class="text-link" to="/tasks">全部事项 →</router-link></div><router-link v-for="t in data.tasks.filter(t => t.status !== 'done').slice(0,3)" :key="t.id" :to="`/tasks/${t.id}`" class="task-row"><div><h3>{{ t.title }}</h3><small>截止 {{ t.due_date }}</small></div><TaskBadges :task="t" /></router-link><p v-if="!data.tasks.some(t => t.status !== 'done')" class="empty">暂无待办事项。</p></section>
    </div></div>
  </template>
</template>

<style scoped>
.meeting-tabs { display:flex; flex-wrap:wrap; gap:0 22px; padding:4px 20px 0; margin-bottom:0; border-bottom:1px solid var(--line) }
.meeting-tabs button { cursor:pointer; display:flex; align-items:center; gap:7px; border:0; border-bottom:3px solid transparent; padding:10px 0 12px; background:white; font:inherit; color:var(--ink); white-space:nowrap }
.meeting-tabs button:hover,.meeting-tabs button[aria-pressed=true] { color:var(--primary) }
.meeting-tabs button[aria-pressed=true] { border-color:currentColor; font-weight:600 }
.meeting-tabs span { font-size:12px; min-width:20px; padding:0 5px; line-height:19px; border:1px solid var(--line); border-radius:10px; font-variant-numeric:tabular-nums }
.meeting-tabs button[aria-pressed=true] span { background:var(--primary); color:white; border-color:var(--primary) }
.task-tabs .text-link { margin-inline-start:auto; align-self:center; padding-block:10px; white-space:nowrap }
.badge.live { color:#186345; border-color:#8bbda9 }
.badge.closing { color:#87521c; border-color:#d6b489 }
@media(max-width:640px){.meeting-tabs{gap:0 12px}.meeting-tabs button{font-size:14px;gap:4px}}
.ongoing-meetings { margin-bottom: 20px; border-inline-start: 3px solid var(--primary); }
.ongoing-meeting { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; padding-block: 12px; }
.ongoing-meeting + .ongoing-meeting { border-top: 1px solid var(--line); }
.ongoing-meeting h3 { margin: 0 0 6px; overflow-wrap: anywhere; }
.ongoing-meeting p { margin: 0; }
.ongoing-meeting .button { margin: 0; white-space: nowrap; }
.delete-meeting-link { margin-inline-start: 12px; padding: 0; border: 0; background: none; color: var(--danger); font: inherit; cursor: pointer; }
.delete-meeting-link:hover { text-decoration: underline; }
.delete-meeting-dialog { width: min(460px, calc(100% - 32px)); padding: 24px; border: 1px solid var(--line); border-top: 3px solid var(--primary); background: #fff; color: var(--ink); }
.delete-meeting-dialog::backdrop { background: rgba(0, 0, 0, .36); }
.delete-meeting-dialog p { margin-block: 14px; overflow-wrap: anywhere; }
.delete-meeting-actions { display: flex; align-items: baseline; justify-content: flex-end; gap: 12px; }
</style>

<style scoped>.overview-layout{display:grid;grid-template-columns:300px minmax(0,1fr);gap:24px;align-items:start}.overview-panels{display:grid;gap:24px;min-width:0}@media(max-width:1100px){.overview-layout{grid-template-columns:280px minmax(0,1fr);gap:16px}}@media(max-width:820px){.overview-layout{grid-template-columns:minmax(0,1fr)}.overview-layout :deep(.meeting-calendar){width:300px;justify-self:start}}</style>
