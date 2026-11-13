<script setup>
import { ref } from 'vue'
import { usePage,state,roleLabel } from '../api'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
const { data, loading, error } = usePage()
let nextGuest = 1
const guests = ref([])
const fields = [['invited','参会'],['required','必到'],['reporter','预计汇报'],['ppt_required','要求 PPT']]
</script>
<template>
  <PageState :loading="loading" :error="error" />
  <template v-if="data"><div class="page-heading"><h1>发布组会</h1></div>
  <BusinessForm action="/meetings/new" class="card form-stack">
    <div class="form-grid"><label>组会名称<input name="title" required maxlength="120"></label><label>地点<input name="location" required maxlength="120"></label><label>开始时间<input type="datetime-local" name="start_at" required></label><label>结束时间<input type="datetime-local" name="end_at" required></label></div>
    <div><h2>组内参会成员与汇报要求</h2><p class="muted">必到、汇报或 PPT 要求均须勾选对应参会成员。</p><div class="table-wrap"><table><thead><tr><th>成员</th><th v-for="[,label] in fields" :key="label">{{ label }}</th></tr></thead><tbody>
      <tr v-for="u in data.users" :key="u.id"><td>{{ u.name }} <small class="muted">{{ roleLabel(u) }}</small></td><td v-for="[name,label] in fields" :key="name"><input type="checkbox" :name="name" :value="u.id" :checked="name === 'invited' || (name==='required' && u.id===state.user.id)" :disabled="u.role === 'teacher' && ['reporter','ppt_required'].includes(name)" :aria-label="u.name + ' ' + label"></td></tr>
    </tbody></table></div></div>
    <div><div class="section-heading"><h2>校外专家（选填）</h2><button type="button" class="button secondary small" :disabled="guests.length >= 10" @click="guests.push({id:nextGuest++,name:'',affiliation:''})">添加专家</button></div><p class="muted">仅登记本场参会情况，不创建账号或开放组内资料；时间和材料分享请线下确认。</p>
      <div v-for="guest in guests" :key="guest.id" class="form-grid spaced"><label>专家姓名<input name="guest_name" v-model="guest.name" maxlength="80" required></label><label>单位（选填）<input name="guest_affiliation" v-model="guest.affiliation" maxlength="120"></label><button type="button" class="button secondary small" @click="guests=guests.filter(g=>g.id!==guest.id)">移除本行</button></div>
    </div><label class="checkbox-line"><input type="checkbox" name="confirmed" value="yes" required>我已与老师及必到人员确认上述时间。</label>
    <div class="form-actions"><router-link class="button secondary" to="/">取消</router-link><button class="button">确认并发布组会</button></div>
  </BusinessForm></template>
</template>
