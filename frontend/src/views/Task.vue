<script setup>
import { usePage, state, stamp, updateLabels } from '../api'
import PageState from '../components/PageState.vue'
import TaskBadges from '../components/TaskBadges.vue'
import BusinessForm from '../components/BusinessForm.vue'
const { data, loading, error } = usePage()
</script>
<template>
  <PageState :loading="loading" :error="error" />
  <template v-if="data"><div class="page-heading"><div><h1>{{ data.task.title }}</h1><p class="muted">负责人 {{ data.task.owner_name }} · 截止 {{ data.task.due_date }}</p></div><TaskBadges :task="data.task" /></div>
    <div class="dashboard-grid"><section class="card"><h2>完成要求</h2><p class="preserve">{{ data.task.requirement }}</p><div class="origin"><p>{{ data.task.meeting_title }} · {{ data.task.report_title }}</p><p class="muted">指导教师：{{data.task.teacher_name}}<template v-if="data.task.recorded_by_name"> · {{data.task.recorded_by_name}}代录 · 教师确认 {{stamp(data.task.confirmed_at)}}</template></p><blockquote>{{ data.task.comment_body }}</blockquote><router-link class="text-link" :to="`/reports/${data.task.report_id}`">查看原汇报、PPT 与点评 →</router-link></div>
      <BusinessForm v-if="state.user.id === data.task.owner_id && data.task.status === 'pending'" :action="`/tasks/${data.task.id}/updates`"><input type="hidden" name="action" value="start"><button class="button">开始处理</button></BusinessForm>
      <BusinessForm v-if="state.user.id === data.task.owner_id && data.task.status === 'active'" :action="`/tasks/${data.task.id}/updates`" enctype="multipart/form-data" class="form-stack spaced">
        <h2>更新进展 / 提交结果</h2><label>进展或结果说明<textarea name="body" required maxlength="10000" rows="5"></textarea></label><label>结果附件（选填）<input type="file" name="attachment" accept=".pdf,.png,.jpg,.jpeg"><small>PDF 或图片，不超过20 MiB；仅提交结果时保存。</small></label>
        <label>关联本人后续汇报（选填）<select name="related_report_id"><option value="">暂不关联</option><option v-for="r in data.related.filter(r => r.id !== data.task.report_id)" :key="r.id" :value="r.id">{{ r.meeting_title }} · {{ r.title }}</option></select></label>
        <div class="form-actions"><button name="action" value="progress" class="button secondary">仅记录进展</button><button name="action" value="submit" class="button">提交结果供验收</button></div>
      </BusinessForm>
      <BusinessForm v-if="state.user.role === 'teacher' && data.task.status === 'review' && data.latest_submission" :action="`/tasks/${data.task.id}/review`" class="form-stack spaced">
        <input type="hidden" name="submission_id" :value="data.latest_submission.id"><h2>验收本次提交</h2><p class="hint">学生提交时间：{{ stamp(data.latest_submission.created_at) }}</p><label>验收意见<textarea name="body" required maxlength="10000" rows="4"></textarea></label><div class="form-actions"><button class="button secondary" name="decision" value="return">退回修改</button><button class="button" name="decision" value="approve">通过验收</button></div>
      </BusinessForm>
      <div v-if="data.task.status === 'review' && state.user.role !== 'teacher'" class="notice spaced">结果已提交，等待老师验收。</div><div v-if="data.task.status === 'done'" class="notice success spaced">老师已通过验收，该事项已完成。</div>
    </section><section class="card"><h2>处理记录</h2><div class="timeline"><article v-for="u in data.updates" :key="u.id" class="timeline-item"><div class="row"><strong>{{ updateLabels[u.kind] }}</strong><span class="muted">{{ u.author_name }}</span></div><small class="muted">{{ stamp(u.created_at) }}<template v-if="u.submission_id"> · 对应提交 #{{ u.submission_id }}</template></small><p class="preserve">{{ u.body }}</p><a v-if="u.attachment_id" class="text-link" :href="`/attachments/${u.attachment_id}/download`">↓ {{ u.original_name }}</a><p v-if="u.related_report_id"><router-link class="text-link" :to="`/reports/${u.related_report_id}`">后续汇报：{{ u.related_report_title }}</router-link></p></article><p v-if="!data.updates.length" class="empty">尚未开始处理。</p></div></section></div>
  </template>
</template>
