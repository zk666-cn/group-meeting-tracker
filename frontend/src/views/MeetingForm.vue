<script setup>
import { ref } from 'vue'
import { usePage,state,roleLabel } from '../api'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
import MeetingAudienceControls from '../components/MeetingAudienceControls.vue'
import MeetingMemberTable from '../components/MeetingMemberTable.vue'
import MeetingTimeFields from '../components/MeetingTimeFields.vue'
import MeetingLocation from '../components/MeetingLocation.vue'
import {useMeetingAudience} from '../meetingAudience'
const { data, loading, error } = usePage()
let nextGuest = 1
const guests = ref([])
const {meetingType,directionId,crossDirections,roster,showAll,visibleUsers,applyAudience,selectCohort}=useMeetingAudience(data)
const start=ref(''),end=ref('')
</script>
<template>
  <PageState :loading="loading" :error="error" />
  <template v-if="data"><div class="page-heading"><h1>发布组会</h1></div>
  <BusinessForm action="/meetings/new" class="card form-stack" error-dialog>
    <MeetingAudienceControls v-model:type="meetingType" v-model:direction-id="directionId" v-model:cross-directions="crossDirections" :directions="data.directions" :users="data.users" @change="applyAudience"/>
    <div class="form-grid"><label>组会名称<input name="title" required maxlength="120"></label><MeetingLocation :locations="data.locations"/></div><MeetingTimeFields v-model:start="start" v-model:end="end"/>
    <div><h2>组内参会成员与汇报要求</h2><label v-if="meetingType!=='all'" class="checkbox-line"><input type="checkbox" v-model="showAll">显示其他方向成员</label><MeetingMemberTable :users="visibleUsers" :roster="roster" :all="meetingType==='all'" :cohorts="meetingType==='direction'" @cohort="selectCohort"/></div>
    <div><div class="section-heading"><h2>校外专家（选填）</h2><button type="button" class="button secondary small" :disabled="guests.length >= 10" @click="guests.push({id:nextGuest++,name:'',affiliation:''})">添加专家</button></div><p class="muted">仅登记本场参会情况，不创建账号或开放组内资料；时间和材料分享请线下确认。</p>
      <div v-for="guest in guests" :key="guest.id" class="form-grid spaced"><label>专家姓名<input name="guest_name" v-model="guest.name" maxlength="80" required></label><label>单位（选填）<input name="guest_affiliation" v-model="guest.affiliation" maxlength="120"></label><button type="button" class="button secondary small" @click="guests=guests.filter(g=>g.id!==guest.id)">移除本行</button></div>
    </div><label class="checkbox-line"><input type="checkbox" name="confirmed" value="yes" required>我已与老师及必到人员确认上述时间。</label>
    <div class="form-actions"><router-link class="button secondary" to="/">取消</router-link><button class="button">确认并发布组会</button></div>
  </BusinessForm></template>
</template>
