<script setup>
import {ref,computed,watch} from 'vue'
import {usePage,state,request} from '../api'
import PageState from '../components/PageState.vue'
import Pagination from '../components/Pagination.vue'
import UiIcon from '../components/UiIcon.vue'
import BusinessForm from '../components/BusinessForm.vue'
const {data,loading,error}=usePage()
const filter=ref('all'),page=ref(1),pageSize=ref(10),dialog=ref(null),editing=ref(null),saving=ref(false),editError=ref('')
const labels={published:'已发论文',submitted:'在投论文',writing:'在写论文',drafting:'撰写中',applied:'申请中',granted:'已授权'}
const options=computed(()=>editing.value?.kind==='paper'?[['published','已发表'],['submitted','在投'],['writing','在写']]:[['drafting','撰写中'],['applied','申请中'],['granted','已授权']])
const filtered=computed(()=>(data.value?.records||[]).filter(r=>filter.value==='all'||(filter.value==='patent'?r.kind==='patent':r.kind==='paper'&&r.status===filter.value)))
const visible=computed(()=>filtered.value.slice((page.value-1)*pageSize.value,page.value*pageSize.value))
watch(filter,()=>{page.value=1})
watch(()=>filtered.value.length,n=>{page.value=Math.min(page.value,Math.max(1,Math.ceil(n/pageSize.value)))})
function edit(row){editing.value=row?{...row,record_date:row.record_date||''}:{kind:'paper',status:'writing',title:'',venue:'',reference_no:'',record_date:'',notes:''};editError.value='';dialog.value.showModal()}
function changeKind(){editing.value.status=editing.value.kind==='paper'?'writing':'applied'}
async function save(){
  if(saving.value||state.pending)return
  saving.value=true;state.pending++;editError.value=''
  try{
    const body=new FormData();for(const k of ['kind','status','title','venue','reference_no','record_date','notes'])body.set(k,editing.value[k]||'')
    body.set('csrf_token',state.csrf)
    const result=await request('/research'+(editing.value.id?'/'+editing.value.id:''),{method:'POST',body,headers:{'X-Form-Submit':'fetch'}})
    if(!result.redirect)throw Error('保存未完成，请重试。')
    dialog.value.close();editing.value=null;state.revision++
  }catch(e){editError.value=e.message}finally{saving.value=false;state.pending--}
}
</script>
<template><PageState :loading="loading" :error="error"/><template v-if="data">
<div class="page-heading"><div><h1>{{data.can_edit?'我的科研成果':data.student.name+'的科研成果'}}</h1><p class="muted">{{data.student.student_no||data.student.username}} · {{data.student.study_level}}<template v-if="data.student.college"> · {{data.student.college}}</template><template v-if="data.student.major"> · {{data.student.major}}</template><template v-if="data.student.major_field">（{{data.student.major_field}}）</template><span v-if="!data.can_edit"> · 学生本人填写</span></p></div><button v-if="data.can_edit" class="button" @click="edit()"><UiIcon name="edit" :size="16"/>新增成果</button><router-link v-else class="text-link" to="/students">返回学生名单</router-link></div>
<section class="card"><div class="research-filters" aria-label="成果类别"><button v-for="[key,label] in [['all','全部'],['published','已发论文'],['submitted','在投论文'],['writing','在写论文'],['patent','专利']]" :key="key" type="button" :data-filter="key" :aria-pressed="filter===key" :class="{selected:filter===key}" @click="filter=key">{{label}} <span>{{key==='all'?data.records.length:data.summary[key]}}</span></button></div>
<div class="table-wrap"><table class="research-table"><thead><tr><th>题目</th><th>类别／状态</th><th>刊物／申请单位</th><th>日期</th><th v-if="data.can_edit">操作</th></tr></thead><tbody><tr v-for="r in visible" :key="r.id"><td><strong>{{r.title}}</strong><small v-if="r.reference_no" class="muted">{{r.kind==='paper'?'编号':'申请号／授权号'}}：{{r.reference_no}}</small><p v-if="r.notes" class="research-notes">{{r.notes}}</p></td><td>{{r.kind==='patent'?'专利 · ':''}}{{labels[r.status]}}</td><td>{{r.venue||'—'}}</td><td class="date-cell">{{r.record_date||'未确定'}}</td><td v-if="data.can_edit"><div class="row-actions"><button class="button secondary small" data-action="edit-research" @click="edit(r)"><UiIcon name="edit" :size="14"/>编辑</button><BusinessForm :action="'/research/'+r.id" confirm="确认删除这条成果记录？"><button class="button secondary small" name="action" value="delete">删除</button></BusinessForm></div></td></tr><tr v-if="!filtered.length"><td :colspan="data.can_edit?5:4" class="empty">暂无{{filter==='all'?'科研成果':filter==='patent'?'专利':labels[filter]}}记录。</td></tr></tbody></table></div>
<Pagination :page="page" :page-size="pageSize" :total="filtered.length" @page="page=$event" @size="pageSize=$event;page=1"/></section>
</template>
<dialog ref="dialog" class="research-dialog" @cancel="saving && $event.preventDefault()"><form v-if="editing" class="form-stack" @submit.prevent="save"><div class="section-heading"><h2>{{editing.id?'编辑成果':'新增成果'}}</h2><button type="button" class="dialog-close" aria-label="关闭成果编辑" :disabled="saving" @click="dialog.close()">×</button></div><p v-if="editError" class="notice error" role="alert">{{editError}}</p>
<div class="form-grid"><label>类别<select name="kind" v-model="editing.kind" :disabled="saving" @change="changeKind"><option value="paper">论文</option><option value="patent">专利</option></select></label><label>状态<select name="status" v-model="editing.status" :disabled="saving"><option v-for="[value,label] in options" :key="value" :value="value">{{label}}</option></select></label></div>
<label>题目<input name="title" v-model="editing.title" required maxlength="200" :disabled="saving"></label><label>{{editing.kind==='paper'?'刊物／会议（选填）':'申请单位（选填）'}}<input name="venue" v-model="editing.venue" maxlength="200" :disabled="saving"></label><label>{{editing.kind==='paper'?'DOI／编号（选填）':'申请号／授权号（选填）'}}<input name="reference_no" v-model="editing.reference_no" maxlength="120" :disabled="saving"></label><label>日期（未确定可留空）<input type="date" name="record_date" v-model="editing.record_date" :max="state.today" :disabled="saving"></label><label>备注（选填）<textarea name="notes" v-model="editing.notes" maxlength="3000" rows="3" :disabled="saving"></textarea></label><div class="form-actions"><button type="button" class="button secondary" :disabled="saving" @click="dialog.close()">取消</button><button class="button" :disabled="saving">保存成果</button></div></form></dialog></template>
<style scoped>
.research-filters{display:flex;gap:18px;flex-wrap:wrap;border-bottom:1px solid var(--line);margin-bottom:8px}.research-filters button{font:inherit;font-size:13px;border:0;border-bottom:2px solid transparent;padding:10px 0;background:white;color:var(--muted);cursor:pointer}.research-filters .selected{color:var(--primary);border-bottom-color:var(--primary)}.research-filters span{margin-left:4px;font-variant-numeric:tabular-nums}.research-table th,.research-table td{padding-top:12px;padding-bottom:12px}.research-table td:first-child>small{display:block;margin-top:4px}.research-table td:first-child{min-width:230px;max-width:480px;overflow-wrap:anywhere}.research-notes{white-space:pre-wrap;margin:4px 0 0;font-size:12px;color:var(--muted)}.research-dialog{width:600px;max-width:calc(100% - 28px);max-height:calc(100vh - 32px);overflow:auto;padding:24px;border:1px solid var(--line);border-radius:4px;background:white;color:var(--ink)}.research-dialog::backdrop{background:rgb(0 0 0 / .35)}.dialog-close{border:0;background:white;font-size:24px;cursor:pointer;color:var(--muted)}
</style>
