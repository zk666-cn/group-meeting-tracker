<script setup>
import { usePage, state, stamp } from '../api'
import TaskBadges from '../components/TaskBadges.vue'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
import LiteratureList from '../components/LiteratureList.vue'
const { data, loading, error } = usePage()
const sections = [['abstract','摘要'],['progress','本次进展'],['problems','遇到的问题'],['next_plan','下一步计划']]
</script>
<template>
  <PageState :loading="loading" :error="error" />
  <template v-if="data"><div class="page-heading"><div><h1>{{ data.report.title }}</h1><p class="muted">{{ data.report.author_name }} · {{ stamp(data.report.updated_at) }} · {{ data.report.shared ? '组内共享' : '未共享' }}</p></div><router-link v-if="state.user.role === 'student' && data.report.author_id === state.user.id && data.report.meeting_status === 'published'" class="button secondary" :to="`/meetings/${data.report.meeting_id}/report`">修改汇报</router-link></div>
    <div class="dashboard-grid"><section class="card prose"><template v-for="[key,label] in sections" :key="key"><h2>{{ label }}</h2><p class="preserve">{{ data.report[key] || '暂未填写' }}</p></template>
      <h2>关联文献与阅读记录</h2><LiteratureList :rows="data.literature"/>
      <h2>PPT 附件</h2><a v-if="data.attachment" class="file-link" :href="`/attachments/${data.attachment.id}/download`"><span class="file-icon">PPT</span><span>{{ data.attachment.original_name }}<small>{{ (data.attachment.size_bytes/1024).toFixed(1) }} KB · 下载附件</small></span><span>↓</span></a><p v-else class="muted">未上传 PPT。</p>
    </section><section class="card"><h2>老师点评与跟进</h2>
      <article v-for="c in data.comments" :key="c.id" class="comment"><div class="row"><strong>{{ c.teacher_name }}<small v-if="c.teacher_title" class="muted"> · {{c.teacher_title}}</small></strong><span v-if="c.after_archive" class="badge">归档后补充</span></div><p class="preserve">{{ c.body }}</p><small class="muted">{{ stamp(c.created_at) }}<template v-if="c.recorded_by_name"> · {{c.recorded_by_name}}代录 · 教师确认 {{stamp(c.confirmed_at)}}</template></small>
        <router-link v-for="t in data.tasks.filter(t => t.comment_id === c.id)" :key="t.id" class="task-row" :to="`/tasks/${t.id}`"><div><h3>{{ t.title }}</h3><small>截止 {{ t.due_date }}</small></div><TaskBadges :task="t" /></router-link>
      </article><p v-if="!data.comments.length" class="empty">{{ data.private ? '暂无点评。' : '个人点评和跟进仅本人和老师可见。' }}</p>
      <p v-if="state.user.role === 'teacher' && !data.can_comment" class="muted">会议开始后可记录点评并布置事项。</p>
      <BusinessForm v-if="data.can_comment" :action="`/reports/${data.report.id}/comments`" class="form-stack spaced">
        <h2>记录点评 <span v-if="data.report.meeting_status === 'archived'" class="badge">归档后补充</span></h2><label>点评内容<textarea name="body" rows="4" required maxlength="10000"></textarea></label>
        <details><summary>同时派发一项跟进事项</summary><div class="form-stack"><p class="muted">负责人：{{ data.report.author_name }}。不派发事项时，以下三项均留空。</p><label>事项名称<input name="task_title" maxlength="160"></label><label>完成要求<textarea name="requirement" maxlength="10000" rows="3"></textarea></label><label>截止日期<input type="date" name="due_date"></label></div></details><button class="button">保存点评与事项</button>
      </BusinessForm>
    </section></div>
    <section class="card spaced"><h2>交流建议与指导意见</h2><p class="muted">建议供汇报人和导师参考，导师认可后可另行点评并派发事项；此处不直接创建或验收任务。</p>
      <article v-for="f in data.feedback" :key="f.id" class="comment"><div class="row"><strong>{{ f.kind === 'expert' ? '专家意见 · '+f.expert_name : '交流建议 · '+f.author_name }}</strong><span class="badge">{{ f.kind === 'expert' ? f.author_name+'代录' : '组内学生' }}</span></div><small class="muted">{{ stamp(f.created_at) }}<template v-if="f.affiliation"> · {{ f.affiliation }}</template></small><p class="preserve">{{ f.body }}</p></article><p v-if="!data.feedback.length" class="empty">暂无可查看的交流建议。</p>
      <BusinessForm v-if="data.can_suggest" :action="`/reports/${data.report.id}/feedback`" class="form-stack spaced"><input type="hidden" name="kind" value="peer"><label>给汇报人的建议<textarea name="body" rows="3" required maxlength="10000"></textarea></label><p class="muted">{{data.is_advisor?'仅汇报人、教师和你本人可见。解除指导关系后，未共享材料将不再开放。':'仅汇报人、教师和你本人可见；取消共享后不能继续访问。'}}</p><button class="button secondary">{{data.is_advisor?'提交指导建议':'提交交流建议'}}</button></BusinessForm>
      <BusinessForm v-if="data.can_record_expert && data.guests.length" :action="`/reports/${data.report.id}/feedback`" class="form-stack spaced"><h3>代录专家意见</h3><input type="hidden" name="kind" value="expert"><label>本场专家<select name="guest_id" required><option v-for="guest in data.guests" :key="guest.id" :value="guest.id">{{ guest.name }}{{ guest.affiliation ? ' · '+guest.affiliation : '' }}</option></select></label><label>专家意见<textarea name="body" rows="3" required maxlength="10000"></textarea></label><p class="muted">明确记录专家来源和当前代录人。仅汇报人、导师及代录人可见。</p><button class="button secondary">保存专家意见</button></BusinessForm>
    </section>
  </template>
</template>
