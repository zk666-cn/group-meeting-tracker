<script setup>
import { ref, watch } from 'vue'
import { state } from '../api'
const props=defineProps({ initial:{type:Array,default:()=>[]} })
const rows=ref([]);let sequence=0
watch(()=>props.initial, value=>{rows.value=value.map(r=>({...r,read_date:r.read_date||'',key:sequence++}))},{immediate:true})
function add(){rows.value.push({key:sequence++,title:'',authors:'',publication_year:'',doi:'',source_url:'',record_type:'background',read_date:'',reading_notes:''})}
</script>
<template><div class="spaced"><div class="section-heading"><h2>关联文献与阅读记录（选填）</h2><button type="button" class="button secondary small" :disabled="rows.length>=50" @click="add">添加文献</button></div><p class="muted">背景引用不代表已阅读。选择本次已阅读时，请填写阅读日期和要点；记录随汇报共享和会后锁定。</p><input type="hidden" name="literature" :value="JSON.stringify(rows)">
<section v-for="row in rows" :key="row.key" class="card form-stack spaced literature-entry"><label>文献题名<input v-model="row.title" required maxlength="500"></label><div class="form-grid"><label>作者<input v-model="row.authors" maxlength="500"></label><label>发表年份<input v-model="row.publication_year" inputmode="numeric" maxlength="4"></label><label>DOI<input v-model="row.doi" maxlength="200"></label><label>原文链接<input v-model="row.source_url" type="url" maxlength="2000" placeholder="https://..."></label></div><label>记录类型<select v-model="row.record_type"><option value="background">背景引用</option><option value="read">本次已阅读（本人登记）</option></select></label><template v-if="row.record_type==='read'"><label>阅读日期<input v-model="row.read_date" type="date" :max="state.today" required></label><label>简短阅读要点<textarea v-model="row.reading_notes" rows="3" required maxlength="10000"></textarea></label></template><button type="button" class="button secondary small" @click="rows=rows.filter(r=>r.key!==row.key)">移除文献</button></section></div></template>
