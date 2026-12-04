<script setup>
import {ref,watch} from 'vue'
import BusinessForm from './BusinessForm.vue'
const props=defineProps({agenda:Object,meeting:Object,manager:Boolean})
const entries=ref([])
watch(()=>props.agenda?.entries, rows=>{entries.value=(rows||[]).map(r=>({user_id:r.user_id,ppt:r.ppt}))},{immediate:true})
function move(index, step){
  const other=index+step
  if(other<0||other>=entries.value.length)return
  const [entry]=entries.value.splice(index,1)
  entries.value.splice(other,0,entry)
}
</script>
<template>
<section v-if="agenda&&(agenda.entries.length||agenda.editable)" class="card spaced">
  <h2>汇报议程</h2>
  <ol v-if="agenda.entries.length" class="talk-order">
    <li v-for="(row,index) in agenda.entries" :key="index">
      <strong>{{row.name}}</strong><small v-if="row.ppt"> · PPT</small>
      <span v-if="row.excused" class="badge warning">已准假</span>
      <span v-else-if="row.acknowledged" class="badge done">已确认</span>
      <span v-else-if="manager&&row.user_id&&meeting.phase==='before'" class="badge">未确认</span>
    </li>
  </ol>
  <BusinessForm v-if="agenda.can_ack" :action="`/meetings/${meeting.id}/agenda/ack`">
    <input type="hidden" name="version" :value="agenda.version">
    <button class="button small">确认收到汇报安排</button>
  </BusinessForm>
  <details v-if="agenda.editable" class="spaced">
    <summary>调整汇报顺序或补位</summary>
    <BusinessForm :action="`/meetings/${meeting.id}/agenda`" class="form-stack spaced" error-dialog>
      <input type="hidden" name="version" :value="agenda.version">
      <input type="hidden" name="schedule_revision" :value="meeting.schedule_revision">
      <input type="hidden" name="entries" :value="JSON.stringify(entries)">
      <div v-for="(row,index) in entries" :key="index" class="agenda-slot">
        <label>第 {{index+1}} 位<select v-model="row.user_id">
          <option :value="null">轮空</option>
          <option v-for="p in agenda.candidates" :key="p.user_id" :value="p.user_id" :disabled="p.excused||entries.some((r,n)=>n!==index&&r.user_id===p.user_id)">{{p.name}}{{p.excused?'（已准假）':''}}</option>
        </select></label>
        <label class="checkbox-line"><input type="checkbox" v-model="row.ppt" :disabled="!row.user_id">需交 PPT</label>
        <div class="row-actions">
          <button type="button" class="button secondary small" :disabled="!index" @click="move(index,-1)">上移</button>
          <button type="button" class="button secondary small" :disabled="index===entries.length-1" @click="move(index,1)">下移</button>
          <button type="button" class="button secondary small" @click="entries.splice(index,1)">移除</button>
        </div>
      </div>
      <button type="button" class="button secondary small" :disabled="entries.length>=200" @click="entries.push({user_id:null,ppt:false})">添加汇报名额</button>
      <label>调整原因<input name="reason" required maxlength="2000"></label>
      <button class="button">保存议程并通知</button>
    </BusinessForm>
  </details>
</section>
</template>
<style scoped>
.talk-order{padding-left:24px;margin:16px 0}.talk-order li{padding:6px 0}.talk-order .badge{margin-left:10px}
.agenda-slot{display:flex;flex-wrap:wrap;align-items:end;gap:12px}.agenda-slot>label:first-child{flex:1;min-width:145px}
</style>
