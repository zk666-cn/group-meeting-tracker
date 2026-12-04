<script setup>
import {ref,watch} from 'vue'
import BusinessForm from './BusinessForm.vue'
const props=defineProps({data:Object})
const report=ref('')
watch(()=>props.data.guidance_reports,rows=>{report.value=rows[0]?.id||''},{immediate:true})
</script>
<template>
<section v-if="data.can_record_expert&&data.recorder_guests.length&&data.guidance_reports.length || data.recorder_expert_notes.length" class="card spaced">
  <h2>专家意见</h2>
  <details v-if="data.can_record_expert&&data.recorder_guests.length&&data.guidance_reports.length">
    <summary>代录专家意见</summary>
    <BusinessForm :action="`/reports/${report}/feedback`" class="form-stack spaced" error-dialog>
      <input type="hidden" name="kind" value="expert">
      <input type="hidden" name="from_affairs" value="yes">
      <div class="form-grid">
        <label>汇报人<select v-model="report" required><option v-for="row in data.guidance_reports" :key="row.id" :value="row.id">{{row.author_name}}</option></select></label>
        <label>专家<select name="guest_id" required><option v-for="guest in data.recorder_guests" :key="guest.id" :value="guest.id">{{guest.name}}{{guest.affiliation?' · '+guest.affiliation:''}}</option></select></label>
      </div>
      <label>意见<textarea name="body" rows="3" required maxlength="10000"></textarea></label>
      <button class="button secondary">保存专家意见</button>
    </BusinessForm>
  </details>
  <article v-for="note in data.recorder_expert_notes" :key="note.id" class="comment">
    <strong>{{note.expert_name}} · {{note.student_name}}的汇报</strong>
    <p class="preserve">{{note.body}}</p>
  </article>
</section>
</template>
