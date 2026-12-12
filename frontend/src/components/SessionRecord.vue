<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import BusinessForm from './BusinessForm.vue'
import { stamp } from '../api'
const props = defineProps({data:Object})
const changes=ref({}), notes=ref(''), removed=ref([]), files=ref([]), input=ref(null)
const editable=computed(()=>props.data.can_edit_notes)
const labels=computed(()=>({present:'已到',absent:props.data.attendance_provisional?'暂未到':'缺席',excused:'已请假',unchecked:'未核对'}))
const value=p=>changes.value[p.user_id] ?? (p.arrived==null ? null : Number(p.arrived))
const category=p=>value(p)==null?'unchecked':value(p)?'present':p.leave_status==='approved'||p.category==='excused'?'excused':'absent'
const counts=computed(()=>{
  const result={present:0,absent:0,excused:0,unchecked:0}
  for(const p of props.data.people) result[category(p)]++
  return result
})
function choose(p,n){
  if(value(p)===n || (p.arrived!=null && Number(p.arrived)===n)) delete changes.value[p.user_id]
  else changes.value[p.user_id]=n
}
const noteChanged=computed(()=>notes.value!==(props.data.notes?.body||''))
const dirty=computed(()=>noteChanged.value||removed.value.length||files.value.length||Object.keys(changes.value).length)
function clearFiles(){
  files.value.forEach(item=>URL.revokeObjectURL(item.url))
  files.value=[]
  if(input.value) input.value.value=''
}
watch(()=>props.data,d=>{
  clearFiles()
  changes.value={}
  removed.value=[]
  notes.value=d.notes?.body||''
},{immediate:true})
onBeforeUnmount(clearFiles)
function syncFiles(){
  const transfer=new DataTransfer()
  files.value.forEach(item=>transfer.items.add(item.file))
  input.value.files=transfer.files
}
function addFiles(event){
  for(const file of event.target.files) files.value.push({file,url:URL.createObjectURL(file)})
  event.target.value=''
  syncFiles()
}
function discard(i){
  URL.revokeObjectURL(files.value[i].url)
  files.value.splice(i,1)
  syncFiles()
}
function toggle(id){
  removed.value=removed.value.includes(id)?removed.value.filter(n=>n!==id):[...removed.value,id]
}
</script>
<template>
<component :is="editable?BusinessForm:'div'" class="card spaced session-sheet"
  :action="'/meetings/'+data.meeting.id+'/record'" enctype="multipart/form-data">
  <input type="hidden" name="schedule_revision" :value="data.meeting.schedule_revision">
  <div class="section-heading"><h2>{{data.can_view_attendance?'出勤登记':'我的出勤'}}</h2>
    <div class="totals"><span v-for="(label,key) in labels" :key="key">{{label}} <b>{{counts[key]}}</b></span></div>
  </div>
  <div class="roll">
    <div v-for="p in data.people" :key="p.user_id" class="person">
      <strong>{{p.name}}</strong>
      <span :class="category(p)">{{labels[category(p)]}}</span>
      <div v-if="data.can_record_attendance" class="options" role="group" :aria-label="p.name+'出勤'">
        <input v-if="p.user_id in changes" type="hidden" :name="'arrival_'+p.user_id" :value="changes[p.user_id]">
        <button v-for="n in [1,0]" :key="n" type="button" :aria-pressed="value(p)===n" @click="choose(p,n)">{{n?'到场':'未到'}}</button>
      </div>
      <small v-else>{{p.checked_at?stamp(p.checked_at):''}}</small>
    </div>
  </div>
  <template v-if="data.can_read_assets">
    <h2 class="minutes">会议纪要</h2>
    <textarea v-if="editable" v-model="notes" :name="noteChanged?'body':undefined" aria-label="会议纪要" rows="4" maxlength="10000" placeholder="记录讨论要点和后续安排"></textarea>
    <p v-else class="preserve">{{data.notes?.body||'未填写纪要'}}</p>
    <small v-if="data.notes" class="muted">{{data.notes.operator_name}} · {{stamp(data.notes.updated_at)}}</small>
    <div class="section-heading minutes"><h2>现场照片</h2>
      <template v-if="editable">
        <input ref="input" type="file" name="photo" multiple hidden style="display:none" accept=".jpg,.jpeg,.png">
        <input ref="picker" type="file" multiple hidden style="display:none" accept=".jpg,.jpeg,.png" @change="addFiles">
        <button class="button secondary small" type="button" @click="$refs.picker.click()">＋ 添加照片</button>
      </template>
    </div>
    <div class="photos">
      <figure v-for="a in data.assets" :key="a.id">
        <a :href="'/meeting-assets/'+a.id+'/preview'" target="_blank" rel="noopener"><img :class="{faded:removed.includes(a.id)}" :src="'/meeting-assets/'+a.id+'/preview'" :alt="a.original_name" loading="lazy"></a>
        <figcaption><a :href="'/meeting-assets/'+a.id+'/download'">下载原图</a>
          <input v-if="removed.includes(a.id)" type="hidden" name="remove_photo" :value="a.id">
          <button v-if="editable" type="button" class="text-link" @click="toggle(a.id)">{{removed.includes(a.id)?'撤销删除':'删除'}}</button>
        </figcaption>
      </figure>
      <figure v-for="(item,i) in files" :key="item.url">
        <img :src="item.url" :alt="item.file.name">
        <figcaption>待上传<button type="button" class="text-link" @click="discard(i)">移除</button></figcaption>
      </figure>
    </div>
    <small v-if="editable" class="muted">支持 JPG、PNG，每次合计不超过 20 MiB。请勿上传未授权的私人汇报内容。</small>
    <p v-else-if="!data.assets.length" class="muted">暂无照片</p>
  </template>
  <div v-if="editable" class="savebar">
    <span role="status">{{removed.length?'保存后将删除 '+removed.length+' 张照片':dirty?'有未保存的更改':''}}</span>
    <button class="button" :disabled="!dirty">保存会议记录</button>
  </div>
</component>
</template>
<style scoped>
.totals,.options,.savebar,figcaption{display:flex;align-items:center}
.totals{flex-wrap:wrap;gap:6px 18px;font-size:14px;color:#635855}
.totals b{color:#801e25;margin-left:4px}
.roll{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr));gap:0 30px}
.person{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:12px;align-items:center;padding:12px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.person span,small{font-size:13px;color:#756965}
.person .present{color:#216847}.person .absent{color:#962621}
.options button{background:white;border:1px solid #d7ccc9;color:#584942;padding:6px 13px;font-size:14px;cursor:pointer}
.options button:first-of-type{border-radius:4px 0 0 4px}
.options button:last-child{border-radius:0 4px 4px 0;margin-left:-1px}
.options button[aria-pressed=true]{background:#84212a;border-color:#84212a;color:white}
.options button:first-of-type[aria-pressed=true]{background:#246449;border-color:#246449}
.minutes{margin:24px 0 12px}
.photos{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,205px),1fr));gap:16px}
figure{margin:0}img{display:block;width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:4px}
.faded{opacity:.3}figcaption{justify-content:space-between;padding:8px 0;font-size:14px}
.savebar{position:sticky;bottom:0;z-index:2;justify-content:flex-end;gap:16px;border-top:1px solid var(--line);background:white;margin-top:18px;padding:12px 0;color:#84212a;font-size:14px}
.savebar button{white-space:nowrap}
</style>
