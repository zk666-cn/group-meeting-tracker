<script setup>
import {ref} from 'vue'
import {state,stamp} from '../api'
import BusinessForm from './BusinessForm.vue'
import GuidanceFields from './GuidanceFields.vue'
const props=defineProps({data:Object})
const editing=ref(null)
const labels={pending:'待教师确认',returned:'已退回',confirmed:'教师已确认'}
const url=suffix=>`/meetings/${props.data.meeting.id}/${suffix}`
</script>
<template><section v-if="data.can_record_guidance||data.recorded_guidance.length" class="card spaced meeting-records"><h2>代录意见与教师确认</h2><p v-if="data.is_recorder" class="muted">代录内容由注明的教师本人确认后，才形成正式点评和事项。</p>
<details v-if="data.can_record_guidance&&data.guidance_reports.length&&data.guidance_teachers.length" class="spaced" :open="!data.recorded_guidance.length"><summary>代录本场教师意见</summary><BusinessForm :action="url('guidance')" class="form-stack spaced" error-dialog><GuidanceFields :reports="data.guidance_reports" :teachers="data.guidance_teachers"/><button class="button">提交教师确认</button></BusinessForm></details>
<p v-else-if="data.can_record_guidance" class="muted">本场需要有已提交的汇报及受邀教师，才能代录教师意见。</p>
<article v-for="r in data.recorded_guidance" :key="r.id+'-'+r.version" class="comment"><div class="section-heading"><strong>{{r.student_name}}的汇报</strong><span class="badge" :class="r.status==='confirmed'?'done':r.status==='returned'?'warning':''">{{labels[r.status]}}</span></div><p class="muted">指导教师：{{r.teacher_name}} · 记录人：{{r.recorder_name}} · {{stamp(r.created_at)}}</p><p class="preserve">{{r.body}}</p><div v-if="r.task_title" class="origin"><strong>拟办事项：{{r.task_title}}</strong><p class="preserve">{{r.requirement}}</p><small>截止 {{r.due_date}}</small></div><p v-if="r.status==='returned'" class="notice warning">退回原因：{{r.review_note}}</p><p v-if="r.confirmed_at" class="muted">教师确认于 {{stamp(r.confirmed_at)}}</p>
<template v-if="r.can_edit"><button v-if="editing!==r.id" type="button" class="button secondary small" @click="editing=r.id">{{r.status==='returned'?'修改并重提':'修改代录'}}</button><BusinessForm v-else :action="url('guidance')" class="form-stack spaced" error-dialog><input type="hidden" name="record_id" :value="r.id"><input type="hidden" name="version" :value="r.version"><GuidanceFields :record="r" :teachers="data.guidance_teachers"/><div class="form-actions"><button type="button" class="button secondary" @click="editing=null">取消</button><button class="button">重新提交教师确认</button></div></BusinessForm></template>
<BusinessForm v-if="r.can_review" :action="url('guidance/'+r.id+'/review')" class="form-stack spaced" error-dialog><input type="hidden" name="version" :value="r.version"><button class="button" name="decision" value="confirm">确认点评{{r.task_title?'并派发事项':''}}</button><details><summary>退回修改</summary><label>退回原因<textarea name="review_note" rows="2" maxlength="2000"></textarea></label><button class="button secondary spaced" name="decision" value="return">退回记录人</button></details></BusinessForm>
<details v-if="r.history.length>1" class="spaced"><summary>处理记录</summary><p v-for="(h,i) in r.history" :key="i" class="muted">{{stamp(h.at)}} · {{ {submit:'记录人提交',return:'教师退回',confirm:'教师确认'}[h.action] }} · 第{{h.version}}版{{h.review_note?'：'+h.review_note:''}}</p></details>
</article><p v-if="!data.recorded_guidance.length" class="empty">暂无代录意见。</p></section></template>
