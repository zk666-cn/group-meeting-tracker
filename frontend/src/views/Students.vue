<script setup>
import { ref } from 'vue'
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
function template() { csv([['姓名','学号','入学年份','培养层次'],['示例同学','20260001','2026','硕士']]) }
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
  try{const body=new FormData();body.set('csrf_token',state.csrf);body.set('action','reset');const result=await request(`/students/${student.id}/manage`,{method:'POST',body});credentials.value=result.credentials;message.value='密码已重置，请下载或复制后发给对应学生。'}catch(e){message.value=e.message}finally{busy.value=false;state.pending--}
}
</script>
<template><PageState :loading="loading" :error="error" /><template v-if="data">
  <div class="page-heading"><h1>学生管理</h1><router-link class="text-link" to="/join-settings">导师注册设置</router-link></div>
  <section class="card"><div class="section-heading"><h2>导入学生名单</h2><button class="button secondary" @click="template">下载CSV模板</button></div><p class="muted">填写姓名、学号、入学年份和培养层次（本科生／硕士／博士）。账号使用学号，初始密码为123456；已有账号跳过，不覆盖密码或年级。</p><label class="spaced">CSV UTF-8 名单<input type="file" name="students" accept=".csv" :disabled="busy" @change="file=$event.target.files[0];rows=[]"></label><button class="button spaced" :disabled="!file || busy" @click="upload(false)">预览名单</button>
    <div v-if="rows.length" class="table-wrap spaced"><table><thead><tr><th>姓名</th><th>学号</th><th>入学年份</th><th>培养层次</th><th>处理方式</th></tr></thead><tbody><tr v-for="r in rows" :key="r.student_no"><td>{{ r.name }}</td><td>{{ r.student_no }}</td><td>{{ r.entry_year }}</td><td>{{ r.study_level }}</td><td>{{ r.existing ? '已有账号，跳过' : '新建学生账号' }}</td></tr></tbody></table><button class="button spaced" :disabled="busy" @click="upload(true)">确认导入</button></div>
    <p v-if="message" class="notice spaced" role="status">{{ message }}</p>
    <div v-if="credentials.length" class="spaced"><h2>新账号与初始密码</h2><p class="hint">请下载后分别发给学生，离开页面后不再显示明文密码。系统只保存密码哈希，可再次重置密码。</p><button class="button secondary spaced" @click="csv([['姓名','账号','初始密码'],...credentials.map(c=>[c.name,c.username,c.password])])">下载账号密码</button><div class="table-wrap"><table><thead><tr><th>姓名</th><th>账号</th><th>初始密码</th></tr></thead><tbody><tr v-for="c in credentials" :key="c.username"><td>{{ c.name }}</td><td>{{ c.username }}</td><td>{{ c.password }}</td></tr></tbody></table></div></div>
  </section>
  <section class="card spaced"><h2>学生名单</h2><div class="table-wrap"><table><thead><tr><th>姓名</th><th>学号／账号</th><th>当前年级</th><th>状态</th><th>学籍信息</th><th>账号操作</th></tr></thead><tbody><tr v-for="s in data.students" :key="s.id"><td>{{ s.name }}</td><td>{{ s.student_no || s.username }}</td><td>{{ s.grade }}<span v-if="s.is_organizer" class="badge">学生组织者</span></td><td>{{ {active:'在组',graduated:'已毕业',withdrawn:'已退学'}[s.account_status] }}</td><td><BusinessForm :action="`/students/${s.id}/manage`" class="form-stack"><label>入学年份<input name="entry_year" type="number" min="1970" :value="s.entry_year" required></label><label>培养层次<select name="study_level" :value="s.study_level || '硕士'"><option>本科生</option><option>硕士</option><option>博士</option></select></label><button name="action" value="profile" class="button secondary small">保存</button></BusinessForm></td><td><template v-if="s.account_status==='active'"><button class="button secondary small" :disabled="busy" @click="reset(s)">重置密码</button><BusinessForm :action="`/students/${s.id}/manage`" class="spaced" :confirm="s.is_organizer ? '确认取消组织权限？该学生将不能继续管理自己负责的组会，导师仍可接管。' : '确认授权该学生组织组会？只允许其管理自己负责的组会，不增加私有材料访问权限。'"><button name="action" :value="s.is_organizer ? 'revoke_organizer' : 'grant_organizer'" class="button secondary small">{{ s.is_organizer ? '取消组织权限' : '设为组织者' }}</button></BusinessForm><BusinessForm :action="`/students/${s.id}/manage`" class="spaced" confirm="确认将该学生移出在组名单并停用账号？历史汇报和事项会保留。"><button name="action" value="graduated" class="button secondary small">毕业移出</button><button name="action" value="withdrawn" class="button secondary small">退学移出</button></BusinessForm></template></td></tr></tbody></table></div></section>
</template></template>
