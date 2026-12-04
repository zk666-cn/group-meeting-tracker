<script setup>
import {ref} from 'vue'
const props=defineProps({reports:Array,teachers:Array,record:Object})
const teacherId=ref(props.record?.teacher_id||props.teachers?.[0]?.id||'')
const reportId=ref(props.record?.report_id||props.reports?.[0]?.id||'')
const body=ref(props.record?.body||''),title=ref(props.record?.task_title||''),requirement=ref(props.record?.requirement||''),due=ref(props.record?.due_date||'')
</script>
<template><div class="form-grid"><label v-if="!record">汇报人<select name="report_id" v-model="reportId" required><option v-for="r in reports" :key="r.id" :value="r.id">{{r.author_name}}的汇报</option></select></label><label>指导教师<select name="teacher_id" v-model="teacherId" required><option v-for="t in teachers" :key="t.id" :value="t.id">{{t.name}}{{t.academic_title?' · '+t.academic_title:''}}</option></select></label></div><label>代录意见<textarea name="body" v-model="body" rows="4" required maxlength="10000"></textarea></label><details :open="!!record?.task_title"><summary>拟布置的跟进事项（选填）</summary><div class="form-stack spaced"><label>事项名称<input name="task_title" v-model="title" maxlength="160"></label><label>完成要求<textarea name="requirement" v-model="requirement" rows="3" maxlength="10000"></textarea></label><label>截止日期<input name="due_date" v-model="due" type="date"></label></div></details></template>
