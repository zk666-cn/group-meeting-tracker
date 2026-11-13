<script setup>
import { ref, computed, watch } from 'vue'
import { usePage, request, state } from '../api'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
const { data, loading, error } = usePage()
const file = ref(null), rows = ref([]), credentials = ref([]), skipped = ref([]), message = ref(''), busy = ref(false)
function csv(rows) {
  const safe = value => '"' + String(value ?? '').replace(/^[=+@-]/, "'$&").replaceAll('"','""') + '"'
  const blob = new Blob(['\ufeff' + rows.map(r => r.map(safe).join(',')).join('\r\n')], {type:'text/csv;charset=utf-8'})
  const url=URL.createObjectURL(blob), link=document.createElement('a');link.href=url;link.download='学生账号名单.csv';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function template() { csv([['姓名','学号','入学年份','培养层次'],['示例同学','20260001','2026','硕']]) }
async function upload(commit) {
  if (!file.value || busy.value || state.pending) return
  busy.value=true;state.pending++;message.value=''
  try {
    const body=new FormData();body.set('students',file.value);body.set('csrf_token',state.csrf)
    const result=await request(commit?'/students/import':'/students/preview',{method:'POST',body})
    if(commit){credentials.value=result.credentials;skipped.value=result.skipped;rows.value=[];message.value=`已创建 ${result.credentials.length} 个学生账号，跳过 ${result.skipped.length} 个已有账号。`;state.revision++}
    else rows.value=result.rows
  }catch(e){message.value=e.message}finally{busy.value=false;state.pending--}
}
async function reset(student) {
  if(state.pending || !confirm('确认重置 '+student.name+' 的登录密码？'))return
  busy.value=true;state.pending++
  try{const body=new FormData();body.set('csrf_token',state.csrf);body.set('action','reset');const result=await request(`/students/${student.id}/manage`,{method:'POST',body});credentials.value=result.credentials;message.value='密码已重置，请下载或复制后发给对应学生。';state.revision++}catch(e){message.value=e.message}finally{busy.value=false;state.pending--}
}

const sortBy=ref('student_no'), sortOrder=ref('asc')
const levelLabels={'博士':'博','硕士':'硕','本科生':'本'}
function sortColumn(field){sortOrder.value=sortBy.value===field?(sortOrder.value==='desc'?'asc':'desc'):'desc';sortBy.value=field}
const ariaSort=field=>sortBy.value===field?(sortOrder.value==='desc'?'descending':'ascending'):'none'
const sortMark=field=>sortBy.value===field?(sortOrder.value==='desc'?' ↓':' ↑'):''
const sortedStudents=computed(()=>[...(data.value?.students||[])].sort((a,b)=>{
  const field=sortBy.value
  const av=field==='student_no'?(a.student_no||a.username):(a[field]??'')
  const bv=field==='student_no'?(b.student_no||b.username):(b[field]??'')
  let diff
  if(field==='entry_year')diff=Number(bv)-Number(av)
  else if(field==='study_level'){const rank={'博士':3,'硕士':2,'本科生':1};diff=(rank[av]||0)-(rank[bv]||0)}
  else diff=String(av).localeCompare(String(bv),'zh-CN',{numeric:true})
  return (diff||a.id-b.id)*(sortOrder.value==='asc'?1:-1)
}))
const editDialog=ref(null), editing=ref(null), editError=ref('')
function edit(student){editing.value={...student,study_level:student.study_level||'硕士',assistant_mentor_id:student.assistant_mentor_id||''};editError.value='';editDialog.value.showModal()}
watch(()=>editing.value?.study_level,level=>{if(editing.value && level!=='硕士')editing.value.assistant_mentor_id=''})
async function saveProfile(){
  if(busy.value||state.pending)return
  busy.value=true;state.pending++;editError.value=''
  try{
    const body=new FormData();body.set('csrf_token',state.csrf);body.set('action','profile');body.set('entry_year',editing.value.entry_year??'');body.set('study_level',editing.value.study_level||'硕士');body.set('assistant_mentor_id',editing.value.study_level==='硕士'?(editing.value.assistant_mentor_id||''):'')
    const result=await request(`/students/${editing.value.id}/manage`,{method:'POST',body,headers:{'X-Form-Submit':'fetch'}})
    if(!result.redirect)throw Error('保存失败，请检查信息。')
    editDialog.value.close();editing.value=null;state.revision++
  }catch(e){editError.value=e.message}finally{busy.value=false;state.pending--}
}
</script>
<template><PageState :loading="loading" :error="error" /><template v-if="data">
  <div class="page-heading"><h1>学生管理</h1><router-link class="text-link" to="/join-settings">导师注册设置</router-link></div>
  <section class="card"><div class="section-heading"><h2>导入学生名单</h2><button class="button secondary" @click="template">下载CSV模板</button></div><p class="muted">填写姓名、学号、入学年份和培养层次（博／硕／本）。账号使用学号，初始密码为123456；已有账号跳过，不覆盖密码或年级。</p><label class="spaced">CSV UTF-8 名单<input type="file" name="students" accept=".csv" :disabled="busy" @change="file=$event.target.files[0];rows=[]"></label><button class="button spaced" :disabled="!file || busy" @click="upload(false)">预览名单</button>
    <div v-if="rows.length" class="table-wrap spaced"><table><thead><tr><th>姓名</th><th>学号</th><th>入学年份</th><th>培养层次</th><th>处理方式</th></tr></thead><tbody><tr v-for="r in rows" :key="r.student_no"><td>{{ r.name }}</td><td>{{ r.student_no }}</td><td>{{ r.entry_year }}</td><td>{{ levelLabels[r.study_level]||r.study_level }}</td><td>{{ r.existing ? '已有账号，跳过' : '新建学生账号' }}</td></tr></tbody></table><button class="button spaced" :disabled="busy" @click="upload(true)">确认导入</button></div>
    <p v-if="message" class="notice spaced" role="status">{{ message }}</p>
    <div v-if="credentials.length" class="spaced"><h2>新账号与初始密码</h2><p class="hint">请下载后分别发给学生，离开页面后不再显示明文密码。系统只保存密码哈希，可再次重置密码。</p><button class="button secondary spaced" @click="csv([['姓名','账号','初始密码'],...credentials.map(c=>[c.name,c.username,c.password])])">下载账号密码</button><div class="table-wrap"><table><thead><tr><th>姓名</th><th>账号</th><th>初始密码</th></tr></thead><tbody><tr v-for="c in credentials" :key="c.username"><td>{{ c.name }}</td><td>{{ c.username }}</td><td>{{ c.password }}</td></tr></tbody></table></div></div>
  </section>
  <section class="card spaced"><div class="section-heading"><h2>学生名单</h2></div><div class="table-wrap"><table class="student-list"><thead><tr><th v-for="[field,label] in [['name','姓名'],['student_no','学号／账号'],['study_level','培养层次'],['entry_year','当前年级'],['account_status','状态']]" :key="field" :aria-sort="ariaSort(field)" @click="sortColumn(field)"><button type="button" class="column-sort" :data-sort="field">{{label}}{{sortMark(field)}}</button></th><th>小导师</th><th>学籍信息</th><th>账号操作</th></tr></thead><tbody><tr v-for="s in sortedStudents" :key="s.id"><td>{{ s.name }}</td><td>{{ s.student_no || s.username }}</td><td>{{levelLabels[s.study_level]||'—'}}</td><td>{{ s.grade }}<span v-if="s.is_organizer" class="badge">学生组织者</span></td><td>{{ {active:'在组',graduated:'已毕业',withdrawn:'已退学'}[s.account_status] }}</td><td>{{s.assistant_mentor_name||'—'}}<small v-if="s.assistant_mentor_name" class="muted"> · {{s.assistant_mentor_role==='teacher'?(s.assistant_mentor_title||'职称待完善'):'博士生'}}</small></td><td><button type="button" class="button secondary small" :disabled="busy" @click="edit(s)">编辑信息</button></td><td><template v-if="s.account_status==='active'"><button class="button secondary small" :disabled="busy" @click="reset(s)">重置密码</button><BusinessForm :action="`/students/${s.id}/manage`" class="spaced" :confirm="s.is_organizer ? '确认取消组织权限？该学生将不能继续管理自己负责的组会，导师仍可接管。' : '确认授权该学生组织组会？只允许其管理自己负责的组会，不增加私有材料访问权限。'"><button name="action" :value="s.is_organizer ? 'revoke_organizer' : 'grant_organizer'" class="button secondary small">{{ s.is_organizer ? '取消组织权限' : '设为组织者' }}</button></BusinessForm><BusinessForm :action="`/students/${s.id}/manage`" class="spaced" confirm="确认将该学生移出在组名单并停用账号？历史汇报和事项会保留。"><button name="action" value="graduated" class="button secondary small">毕业移出</button><button name="action" value="withdrawn" class="button secondary small">退学移出</button></BusinessForm></template></td></tr></tbody></table></div></section>
</template>
<dialog ref="editDialog" class="student-edit-dialog" @cancel="busy && $event.preventDefault()"><form v-if="editing" class="form-stack" @submit.prevent="saveProfile">
  <div class="section-heading"><h2>修改学籍信息</h2><button type="button" class="dialog-close" aria-label="关闭编辑" :disabled="busy" @click="editDialog.close()">×</button></div>
  <p>{{editing.name}} · {{editing.student_no||editing.username}}</p><p v-if="editError" class="notice error" role="alert">{{editError}}</p>
  <label>入学年份<input name="entry_year" type="number" min="1970" required v-model="editing.entry_year" :disabled="busy"></label>
  <label>培养层次<select name="study_level" v-model="editing.study_level" :disabled="busy"><option value="博士">博</option><option value="硕士">硕</option><option value="本科生">本</option></select></label>
  <label v-if="editing.study_level==='硕士'">小导师（可不设置）<select name="assistant_mentor_id" v-model="editing.assistant_mentor_id" :disabled="busy || editing.account_status!=='active'"><option value="">不设置小导师</option><option v-for="m in (data?.mentor_candidates||[]).filter(m=>m.id!==editing.id)" :key="m.id" :value="m.id">{{m.name}} · {{m.role==='teacher'?(m.academic_title||'教师小导师'):'博士生'}}</option></select></label>
  <div class="form-actions"><button type="button" class="button secondary" :disabled="busy" @click="editDialog.close()">取消</button><button class="button" :disabled="busy">保存修改</button></div>
</form></dialog>
</template>
<style scoped>
.student-list th[aria-sort] {cursor:pointer}
.column-sort {font:inherit;color:inherit;border:0;background:white;padding:0;cursor:pointer;white-space:nowrap;text-align:left}
.column-sort:hover {color:var(--primary)}
.student-edit-dialog {width:440px;max-width:calc(100% - 28px);max-height:calc(100vh - 32px);overflow:auto;border:1px solid var(--line);border-radius:4px;padding:24px;color:var(--ink);background:white}
.student-edit-dialog::backdrop {background:rgb(0 0 0 / .35)}
.student-edit-dialog h2 {margin:0}
.dialog-close {border:0;background:white;font-size:24px;cursor:pointer;color:var(--muted)}
</style>
