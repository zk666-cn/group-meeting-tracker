<script setup>
import {ref,computed} from 'vue'
import {request,state} from '../api'
const data=ref(null),dialog=ref(null),editing=ref(null),selected=ref([]),search=ref(''),saving=ref(false),editError=ref('')
const visibleMembers=computed(()=>(data.value?.members||[]).filter(u=>!search.value||u.name.includes(search.value)))
function choose(id){const row=data.value?.directions.find(d=>d.id===Number(id));editing.value=row?{...row}:{name:'',description:''};selected.value=[...(row?.member_ids||[])];search.value='';editError.value=''}
async function open(){try{const body=await request('/api/directions');data.value=body.data;choose(data.value.directions[0]?.id);dialog.value.showModal()}catch(e){state.messages=[['error',e.message]]}}
defineExpose({open})
async function save(){
  if(saving.value||state.pending)return
  saving.value=true;state.pending++;editError.value=''
  try{const body=new FormData();body.set('csrf_token',state.csrf);body.set('name',editing.value.name);body.set('description',editing.value.description);for(const id of selected.value)body.append('members',id)
    const result=await request('/directions'+(editing.value.id?'/'+editing.value.id:''),{method:'POST',body,headers:{'X-Form-Submit':'fetch'}})
    if(!result.redirect)throw Error('保存未完成。')
    dialog.value.close();editing.value=null;state.revision++
  }catch(e){editError.value=e.message}finally{saving.value=false;state.pending--}
}
</script>
<template><dialog ref="dialog" class="direction-dialog" @cancel="saving && $event.preventDefault()"><form v-if="editing" class="form-stack" @submit.prevent="save"><div class="section-heading"><h2>研究方向设置</h2><button type="button" class="dialog-close" aria-label="关闭方向编辑" :disabled="saving" @click="dialog.close()">×</button></div><p v-if="editError" class="notice error" role="alert">{{editError}}</p><label>选择方向<select aria-label="设置研究方向" :value="editing.id||''" :disabled="saving" @change="choose($event.target.value)"><option value="">新增方向</option><option v-for="d in data?.directions||[]" :key="d.id" :value="d.id">{{d.name}}</option></select></label><label>方向名称<input name="name" v-model="editing.name" required maxlength="80" :disabled="saving"></label><label>说明（选填）<textarea name="description" v-model="editing.description" maxlength="2000" rows="2" :disabled="saving"></textarea></label><div class="section-heading"><h3>固定成员 · 已选{{selected.length}}人</h3><input class="member-search" v-model="search" placeholder="按姓名查找" aria-label="查找方向成员"></div><p class="hint">每人设置一个主要研究方向。选择其他方向的成员会调整其归属，已有组会名单不变。</p><div class="member-selection"><label v-for="u in visibleMembers" :key="u.id" class="checkbox-line"><input type="checkbox" :value="u.id" v-model="selected" :disabled="saving">{{u.name}} · {{u.role==='teacher'?'教师小导师':u.study_level}}<small v-if="u.direction_id && u.direction_id!==editing.id">（{{data.directions.find(d=>d.id===u.direction_id)?.name}}）</small></label></div><div class="form-actions"><button type="button" class="button secondary" :disabled="saving" @click="dialog.close()">取消</button><button class="button" :disabled="saving">保存方向与成员</button></div></form></dialog></template>
<style scoped>
.direction-dialog{width:760px;max-width:calc(100% - 28px);max-height:calc(100vh - 32px);overflow:auto;padding:24px;border:1px solid var(--line);border-radius:4px;background:white;color:var(--ink)}.direction-dialog::backdrop{background:rgb(0 0 0 / .35)}.member-selection{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;max-height:300px;overflow:auto;padding:8px 0}.member-selection label{font-size:13px}.member-selection small{color:var(--muted)}.member-search{max-width:180px}.direction-members{display:flex;flex-direction:column;gap:5px;margin-top:10px;font-size:12px}.direction-description{max-width:320px;white-space:pre-wrap;overflow-wrap:anywhere}.dialog-close{border:0;background:white;color:var(--muted);font-size:24px;cursor:pointer}
</style>
