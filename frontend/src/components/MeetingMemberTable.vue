<script setup>
import {computed} from 'vue'
import {roleLabel} from '../api'
const props=defineProps({users:Array,roster:Object,all:Boolean,cohorts:Boolean})
const emit=defineEmits(['cohort'])
const selected=computed(()=>Object.values(props.roster||{}).filter(r=>r.invited).length)
function change(user,key,value){
 const row=props.roster[user.id];row[key]=value
 if(key==='invited'&&!value){row.required=false;row.reporter=false;row.ppt_required=false}
 if(key==='required'&&value)row.invited=true
}
function reporting(user,value){
 const row=props.roster[user.id];row.reporter=value!=='none';row.ppt_required=value==='ppt'
 if(row.reporter)row.invited=true
}
</script>
<template><div v-if="cohorts" class="row-actions"><span>快速选人</span><button type="button" class="button secondary small" @click="emit('cohort','graduate')">研究生例会</button><button type="button" class="button secondary small" @click="emit('cohort','undergraduate')">本科生辅导</button></div><p class="muted">已选 {{selected}} 人。选择必到或汇报时自动加入参会；取消参会会同步清除该成员要求。</p><div class="table-wrap"><table><thead><tr><th>成员</th><th>参会</th><th>必到</th><th>汇报要求</th></tr></thead><tbody><tr v-for="u in users" :key="u.id"><td>{{u.name}} <small class="muted">{{roleLabel(u)}}</small></td><td><input type="checkbox" name="invited" :value="u.id" v-model="roster[u.id].invited" :disabled="all" :aria-label="u.name+' 参会'" @change="change(u,'invited',$event.target.checked)"></td><td><input type="checkbox" name="required" :value="u.id" v-model="roster[u.id].required" :disabled="all" :aria-label="u.name+' 必到'" @change="change(u,'required',$event.target.checked)"></td><td><template v-if="u.role==='student'"><select :value="roster[u.id].reporter?(roster[u.id].ppt_required?'ppt':'text'):'none'" :aria-label="u.name+' 汇报要求'" @change="reporting(u,$event.target.value)"><option value="none">不汇报</option><option value="text">口头／文字汇报</option><option value="ppt">汇报并提交PPT</option></select><input v-if="roster[u.id].reporter" type="hidden" name="reporter" :value="u.id"><input v-if="roster[u.id].ppt_required" type="hidden" name="ppt_required" :value="u.id"></template><span v-else class="muted">教师无需提交学生汇报</span></td></tr></tbody></table></div></template>
<style scoped>select{min-width:150px;font-size:13px}</style>
