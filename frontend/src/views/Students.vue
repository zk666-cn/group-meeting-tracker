<script setup>
import { ref, computed, watch } from 'vue'
import { usePage, request, state } from '../api'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
import Pagination from '../components/Pagination.vue'
import UiIcon from '../components/UiIcon.vue'
import AcademicFields from '../components/AcademicFields.vue'
import DirectionSettings from '../components/DirectionSettings.vue'
const directionSettings=ref(null)
const { data, loading, error } = usePage()
const file = ref(null), rows = ref([]), credentials = ref([]), skipped = ref([]), message = ref(''), busy = ref(false)
function csv(rows) {
  const safe = value => '"' + String(value ?? '').replace(/^[=+@-]/, "'$&").replaceAll('"','""') + '"'
  const blob = new Blob(['\ufeff' + rows.map(r => r.map(safe).join(',')).join('\r\n')], {type:'text/csv;charset=utf-8'})
  const url=URL.createObjectURL(blob), link=document.createElement('a');link.href=url;link.download='学生账号名单.csv';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function template() { csv([['姓名','学号','入学年份','培养层次','学院','学位类型','专业','专业领域'],['示例同学','20260001','2026','硕','计算机科学与技术学院','专硕','计算机技术','']]) }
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
const page=ref(1),pageSize=ref(10)
const visibleStudents=computed(()=>sortedStudents.value.slice((page.value-1)*pageSize.value,page.value*pageSize.value))
watch([sortBy,sortOrder,pageSize],()=>{page.value=1})
watch(()=>data.value?.students.length,n=>{if(n!==undefined)page.value=Math.min(page.value,Math.max(1,Math.ceil(n/pageSize.value)))})
function placeActions(event){
  const target=document.getElementById(event.currentTarget.getAttribute('popovertarget')),rect=event.currentTarget.getBoundingClientRect()
  const place=()=>{const height=target.getBoundingClientRect().height||190;target.style.left=Math.max(8,Math.min(innerWidth-220,rect.right-210))+'px';target.style.top=Math.max(8,rect.bottom+height+8<=innerHeight?rect.bottom+5:rect.top-height-5)+'px'}
  place();requestAnimationFrame(()=>{if(target.matches(':popover-open'))place()})
}
function closeActions(){for(const el of document.querySelectorAll('.student-actions-popover:popover-open'))el.hidePopover()}
const editDialog=ref(null), editing=ref(null), editError=ref('')
function edit(student){editing.value={...student,study_level:student.study_level||'硕士',assistant_mentor_id:student.assistant_mentor_id||''};editError.value='';editDialog.value.showModal()}
watch(()=>editing.value?.study_level,level=>{if(editing.value && level!=='硕士')editing.value.assistant_mentor_id=''})
async function saveProfile(){
  if(busy.value||state.pending)return
  busy.value=true;state.pending++;editError.value=''
  try{
    const body=new FormData();body.set('csrf_token',state.csrf);body.set('action','profile');body.set('direction_id',editing.value.direction_id||'');for(const k of ['college','degree_type','major','major_field'])body.set(k,editing.value[k]||'');body.set('entry_year',editing.value.entry_year??'');body.set('study_level',editing.value.study_level||'硕士');body.set('assistant_mentor_id',editing.value.study_level==='硕士'?(editing.value.assistant_mentor_id||''):'')
    const result=await request(`/students/${editing.value.id}/manage`,{method:'POST',body,headers:{'X-Form-Submit':'fetch'}})
    if(!result.redirect)throw Error('保存失败，请检查信息。')
    editDialog.value.close();editing.value=null;state.revision++
  }catch(e){editError.value=e.message}finally{busy.value=false;state.pending--}
}
</script>
<template><PageState :loading="loading" :error="error" /><template v-if="data">
  <div class="page-heading"><h1>学生管理</h1><div class="heading-actions"><button class="button secondary small" @click="directionSettings.open()">方向设置</button><router-link class="text-link" to="/join-settings">导师注册设置</router-link></div></div><DirectionSettings ref="directionSettings"/>
  <section class="card"><div class="section-heading"><h2>导入学生名单</h2><button class="button secondary" @click="template">下载CSV模板</button></div><p class="muted">填写姓名、学号、入学年份和培养层次（博／硕／本），可补充学院、学位类型、专业和专业领域；原四列名单仍可导入。账号使用学号，初始密码为123456；已有账号跳过，不覆盖密码或年级。</p><label class="spaced">CSV UTF-8 名单<input type="file" name="students" accept=".csv" :disabled="busy" @change="file=$event.target.files[0];rows=[]"></label><button class="button spaced" :disabled="!file || busy" @click="upload(false)">预览名单</button>
    <div v-if="rows.length" class="table-wrap spaced"><table><thead><tr><th>姓名</th><th>学号</th><th>入学年份</th><th>培养层次</th><th>处理方式</th></tr></thead><tbody><tr v-for="r in rows" :key="r.student_no"><td>{{ r.name }}</td><td>{{ r.student_no }}</td><td>{{ r.entry_year }}</td><td>{{ levelLabels[r.study_level]||r.study_level }}</td><td>{{ r.existing ? '已有账号，跳过' : '新建学生账号' }}</td></tr></tbody></table><button class="button spaced" :disabled="busy" @click="upload(true)">确认导入</button></div>
    <p v-if="message" class="notice spaced" role="status">{{ message }}</p>
    <div v-if="credentials.length" class="spaced"><h2>新账号与初始密码</h2><p class="hint">请下载后分别发给学生，离开页面后不再显示明文密码。系统只保存密码哈希，可再次重置密码。</p><button class="button secondary spaced" @click="csv([['姓名','账号','初始密码'],...credentials.map(c=>[c.name,c.username,c.password])])">下载账号密码</button><div class="table-wrap"><table><thead><tr><th>姓名</th><th>账号</th><th>初始密码</th></tr></thead><tbody><tr v-for="c in credentials" :key="c.username"><td>{{ c.name }}</td><td>{{ c.username }}</td><td>{{ c.password }}</td></tr></tbody></table></div></div>
  </section>
  <section class="card spaced"><div class="section-heading"><h2>学生名单</h2></div><div class="table-wrap"><table class="student-list"><thead><tr><th v-for="[field,label] in [['name','姓名／成果'],['student_no','学号／账号'],['study_level','培养层次'],['direction_name','研究方向'],['entry_year','当前年级'],['account_status','状态']]" :key="field" :aria-sort="ariaSort(field)" @click="sortColumn(field)"><button type="button" class="column-sort" :data-sort="field">{{label}}{{sortMark(field)}}</button></th><th>学院／专业</th><th>小导师</th><th>操作</th></tr></thead><tbody><tr v-for="s in visibleStudents" :key="s.id"><td><router-link :to="`/students/${s.id}/research`" title="查看科研成果">{{s.name}}</router-link><small class="muted">论文 {{s.research_summary.published+s.research_summary.submitted+s.research_summary.writing}} · 专利 {{s.research_summary.patent}}</small></td><td>{{ s.student_no || s.username }}</td><td>{{levelLabels[s.study_level]||'—'}}</td><td>{{s.direction_name||'未分配'}}</td><td>{{ s.grade }}</td><td>{{ {active:'在组',suspended:'休学',graduated:'已毕业',withdrawn:'已退学'}[s.account_status] }}</td><td class="academic-cell">{{s.college==='计算机科学与技术学院'?'计算机学院':s.college==='大数据与信息工程学院'?'大数据学院':s.college||'待完善'}}<small>{{s.major||'专业待完善'}}<template v-if="s.degree_type"> · {{s.study_level==='博士'?(s.degree_type==='academic'?'学博':'专博'):(s.degree_type==='academic'?'学硕':'专硕')}}</template></small><small v-if="s.major_field">{{s.major_field}}</small></td><td>{{s.assistant_mentor_name||'—'}}<small v-if="s.assistant_mentor_name" class="muted"> · {{s.assistant_mentor_role==='teacher'?(s.assistant_mentor_title||'职称待完善'):'博士生'}}</small></td><td><div class="row-actions"><button type="button" class="button secondary small" data-action="edit-student" :disabled="busy || state.pending>0" @click="edit(s)"><UiIcon name="edit" :size="15"/>编辑信息</button><button type="button" class="button secondary small" :popovertarget="'student-actions-'+s.id" :aria-label="s.name+'的更多操作'" @click="placeActions"><UiIcon name="more" :size="15"/>更多</button></div>
<div :id="'student-actions-'+s.id" popover class="student-actions-popover" :aria-label="s.name+'账号操作'"><template v-if="s.account_status==='active'"><button type="button" data-action="reset-password" :disabled="busy || state.pending>0" @click="closeActions();reset(s)"><UiIcon name="key" :size="15"/>重置密码</button><BusinessForm v-if="s.study_level==='硕士'" :action="`/students/${s.id}/manage`" :confirm="s.master_organizer?'撤销组织权限并由大导师接管尚未结束的组会？':null"><button name="action" :value="s.master_organizer?'revoke_master_organizer':'grant_master_organizer'">{{s.master_organizer?'撤销组会组织权':'开通组会组织权'}}</button></BusinessForm><div class="action-divider"></div><BusinessForm :action="`/students/${s.id}/manage`" confirm="确认办理休学？保留账号和历史资料，暂停纳入新组会；已有会议请在会务中协调请假。"><button name="action" value="suspend"><UiIcon name="leave" :size="15"/>办理休学</button></BusinessForm><BusinessForm :action="`/students/${s.id}/manage`" confirm="确认毕业移出并停用账号？历史资料保留。"><button name="action" value="graduated" class="danger-action"><UiIcon name="mentors" :size="15"/>毕业移出</button></BusinessForm><BusinessForm :action="`/students/${s.id}/manage`" confirm="确认退学移出并停用账号？历史资料保留。"><button name="action" value="withdrawn" class="danger-action"><UiIcon name="leave" :size="15"/>退学移出</button></BusinessForm></template><BusinessForm v-else-if="s.account_status==='suspended'" :action="`/students/${s.id}/manage`" confirm="确认该学生复学并恢复在组状态？"><button name="action" value="resume">办理复学</button></BusinessForm><p v-else class="muted">账号已停用，历史资料保留。</p></div></td></tr></tbody></table></div><Pagination :page="page" :page-size="pageSize" :total="sortedStudents.length" @page="page=$event" @size="pageSize=$event;page=1"/></section>
</template>
<dialog ref="editDialog" class="student-edit-dialog" @cancel="busy && $event.preventDefault()"><form v-if="editing" class="form-stack" @submit.prevent="saveProfile">
  <div class="section-heading"><h2>修改学籍信息</h2><button type="button" class="dialog-close" aria-label="关闭编辑" :disabled="busy" @click="editDialog.close()">×</button></div>
  <p>{{editing.name}} · {{editing.student_no||editing.username}}</p><p v-if="editError" class="notice error" role="alert">{{editError}}</p>
  <label>入学年份<input name="entry_year" type="number" min="1970" required v-model="editing.entry_year" :disabled="busy"></label>
  <label>培养层次<select name="study_level" v-model="editing.study_level" :disabled="busy"><option value="博士">博</option><option value="硕士">硕</option><option value="本科生">本</option></select></label>
  <AcademicFields :key="editing.id" v-model="editing" :catalog="data?.academic_catalog" :disabled="busy"/>
  <label>组内研究方向<select name="direction_id" v-model="editing.direction_id" :disabled="busy"><option :value="null">未分配</option><option v-for="d in data?.directions||[]" :key="d.id" :value="d.id">{{d.name}}</option></select></label>
  <label v-if="editing.study_level==='硕士'">小导师（可不设置）<select name="assistant_mentor_id" v-model="editing.assistant_mentor_id" :disabled="busy || editing.account_status!=='active'"><option value="">不设置小导师</option><option v-for="m in (data?.mentor_candidates||[]).filter(m=>m.id!==editing.id)" :key="m.id" :value="m.id">{{m.name}} · {{m.role==='teacher'?(m.academic_title||'教师小导师'):'博士生'}}</option></select></label>
  <div class="form-actions"><button type="button" class="button secondary" :disabled="busy" @click="editDialog.close()">取消</button><button class="button" :disabled="busy">保存修改</button></div>
</form></dialog>
</template>
<style scoped>
.student-list td{padding-top:12px;padding-bottom:12px}
.academic-cell{min-width:130px;max-width:210px;overflow-wrap:anywhere}.academic-cell small{display:block;font-size:11px;color:var(--muted)}
.student-list td:first-child small{display:block;margin-top:3px;font-size:11px}
.student-actions-popover{position:fixed;margin:0;width:210px;max-height:calc(100vh - 16px);overflow:auto;padding:6px;border:1px solid var(--line);border-radius:4px;background:white;color:var(--ink);box-shadow:0 6px 22px #0002}
.student-actions-popover button{display:flex;align-items:center;gap:8px;width:100%;border:0;border-radius:2px;background:white;color:var(--ink);padding:8px 10px;font:inherit;font-size:12px;text-align:left;cursor:pointer}
.student-actions-popover button:hover{color:var(--primary);text-decoration:underline}.student-actions-popover .danger-action{color:var(--danger)}.action-divider{height:1px;background:var(--line);margin:4px 2px}
.student-list th[aria-sort] {cursor:pointer}
.column-sort {font:inherit;color:inherit;border:0;background:white;padding:0;cursor:pointer;white-space:nowrap;text-align:left}
.column-sort:hover {color:var(--primary)}
.student-edit-dialog {width:650px;max-width:calc(100% - 28px);max-height:calc(100vh - 32px);overflow:auto;border:1px solid var(--line);border-radius:4px;padding:24px;color:var(--ink);background:white}
.student-edit-dialog::backdrop {background:rgb(0 0 0 / .35)}
.student-edit-dialog h2 {margin:0}
.dialog-close {border:0;background:white;font-size:24px;cursor:pointer;color:var(--muted)}
</style>
