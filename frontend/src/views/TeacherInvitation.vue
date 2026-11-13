<script setup>
import {ref} from 'vue'
import { usePage } from '../api'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
import {roleLabel,state,request,session} from '../api'
const { data, loading, error } = usePage()
const dialog=ref(null),editing=ref(null),saving=ref(false),editError=ref('')
function edit(mentor){editing.value={...mentor,academic_title:mentor.academic_title||''};editError.value='';dialog.value.showModal()}
async function save(){
  if(saving.value||state.pending)return
  saving.value=true;state.pending++;editError.value=''
  try{
    const body=new FormData();body.set('academic_title',editing.value.academic_title);body.set('csrf_token',state.csrf)
    const result=await request(`/mentors/${editing.value.id}/profile`,{method:'POST',body,headers:{'X-Form-Submit':'fetch'}})
    if(!result.redirect)throw Error('保存未完成。')
    dialog.value.close();editing.value=null;await session();state.revision++
  }catch(e){editError.value=e.message}finally{saving.value=false;state.pending--}
}
</script>
<template><PageState :loading="loading" :error="error" /><template v-if="data"><div class="page-heading"><h1>导师注册设置</h1><router-link to="/students" class="text-link">学生管理</router-link></div><section class="card narrow"><h2>{{ data.settings.group_name || '本课题组' }}</h2><p>将加入码提供给参与指导的小导师，注册后可开展组会及指导工作。</p><p class="hint spaced">{{ data.settings.enabled ? '导师注册已开放' : '导师注册已关闭' }}</p><label v-if="data.settings.invite_code" class="spaced">当前导师加入码<input readonly :value="data.settings.invite_code" aria-label="当前导师加入码" @focus="$event.target.select()"></label><BusinessForm action="/join-settings" class="spaced" confirm="确认更换导师加入码？原码将立即失效。"><button class="button" name="action" value="rotate">生成或更换导师加入码</button></BusinessForm><BusinessForm v-if="data.settings.invite_code" action="/join-settings" class="spaced"><button class="button secondary" name="action" :value="data.settings.enabled ? 'pause' : 'resume'">{{ data.settings.enabled ? '关闭导师注册' : '开放导师注册' }}</button></BusinessForm></section>
<section class="card narrow spaced"><h2>组内导师</h2><div v-for="mentor in data.mentors" :key="mentor.id" class="list-item"><div><strong>{{mentor.name}}</strong><p class="muted">{{mentor.username}} · {{roleLabel({...mentor,role:'teacher'})}}<template v-if="!mentor.academic_title"> · 职称待完善</template></p></div><div class="heading-actions"><button v-if="data.can_assign_mentors || mentor.id===state.user.id" class="button secondary small" @click="edit(mentor)">设置职称</button><BusinessForm v-if="data.can_assign_mentors" :action="`/mentors/${mentor.id}/type`" :confirm="mentor.mentor_type==='assistant'?'确认设为大导师？其当前小导师带生关联将取消。':'确认设为小导师？'"><button name="mentor_type" :value="mentor.mentor_type==='primary'?'assistant':'primary'" class="button secondary small">{{mentor.mentor_type==='primary'?'设为小导师':'设为大导师'}}</button></BusinessForm></div></div></section>
</template><dialog ref="dialog" class="mentor-dialog" @cancel="saving && $event.preventDefault()"><form v-if="editing" class="form-stack" @submit.prevent="save"><h2>{{editing.name}} · 职称</h2><p v-if="editError" class="notice error">{{editError}}</p><label>职称<select name="academic_title" v-model="editing.academic_title" required :disabled="saving"><option value="" disabled>请选择</option><option>教授</option><option>副教授</option><option>讲师</option></select></label><div class="form-actions"><button type="button" class="button secondary" :disabled="saving" @click="dialog.close()">取消</button><button class="button" :disabled="saving">保存职称</button></div></form></dialog></template>
<style scoped>.mentor-dialog{width:420px;max-width:calc(100% - 28px);padding:24px;border:1px solid var(--line);border-radius:4px;background:white;color:var(--ink)}.mentor-dialog::backdrop{background:rgb(0 0 0 / .35)}</style>
