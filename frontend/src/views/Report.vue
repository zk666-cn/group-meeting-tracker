<script setup>
import { usePage, state, stamp } from '../api'
import TaskBadges from '../components/TaskBadges.vue'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
const { data, loading, error } = usePage()
const sections = [['abstract','摘要'],['progress','本次进展'],['problems','遇到的问题'],['next_plan','下一步计划']]
</script>
<template>
  <PageState :loading="loading" :error="error" />
  <template v-if="data"><div class="page-heading"><div><h1>{{ data.report.title }}</h1><p class="muted">{{ data.report.author_name }} · {{ stamp(data.report.updated_at) }} · {{ data.report.shared ? '组内共享' : '仅本人和老师可见' }}</p></div><router-link v-if="state.user.role === 'student' && data.report.author_id === state.user.id && data.report.meeting_status === 'published'" class="button secondary" :to="`/meetings/${data.report.meeting_id}/report`">修改汇报</router-link></div>
    <div class="dashboard-grid"><section class="card prose"><template v-for="[key,label] in sections" :key="key"><h2>{{ label }}</h2><p class="preserve">{{ data.report[key] || '暂未填写' }}</p></template>
      <h2>PPT 附件</h2><a v-if="data.attachment" class="file-link" :href="`/attachments/${data.attachment.id}/download`"><span class="file-icon">PPT</span><span>{{ data.attachment.original_name }}<small>{{ (data.attachment.size_bytes/1024).toFixed(1) }} KB · 下载附件</small></span><span>↓</span></a><p v-else class="muted">未上传 PPT。</p>
    </section><section class="card"><h2>老师点评与跟进</h2>
      <article v-for="c in data.comments" :key="c.id" class="comment"><div class="row"><strong>{{ c.teacher_name }}</strong><span v-if="c.after_archive" class="badge">归档后补充</span></div><p class="preserve">{{ c.body }}</p><small class="muted">{{ stamp(c.created_at) }}</small>
        <router-link v-for="t in data.tasks.filter(t => t.comment_id === c.id)" :key="t.id" class="task-row" :to="`/tasks/${t.id}`"><div><h3>{{ t.title }}</h3><small>截止 {{ t.due_date }}</small></div><TaskBadges :task="t" /></router-link>
      </article><p v-if="!data.comments.length" class="empty">{{ data.private ? '暂无点评，老师可在组会结束后补充。' : '个人点评和跟进仅本人和老师可见。' }}</p>
      <BusinessForm v-if="state.user.role === 'teacher' && ['ended','archived'].includes(data.report.meeting_status)" :action="`/reports/${data.report.id}/comments`" class="form-stack spaced">
        <h2>补充点评 <span v-if="data.report.meeting_status === 'archived'" class="badge">归档后补充</span></h2><label>点评内容<textarea name="body" rows="4" required maxlength="10000"></textarea></label>
        <details><summary>同时派发一项跟进事项</summary><div class="form-stack"><p class="muted">负责人：{{ data.report.author_name }}。不派发事项时，以下三项均留空。</p><label>事项名称<input name="task_title" maxlength="160"></label><label>完成要求<textarea name="requirement" maxlength="10000" rows="3"></textarea></label><label>截止日期<input type="date" name="due_date"></label></div></details><button class="button">保存点评与事项</button>
      </BusinessForm>
    </section></div>
  </template>
</template>
