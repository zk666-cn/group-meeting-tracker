<script setup>
import {ref,watch,computed} from 'vue'
import {usePage,state,roleLabel} from '../api'
import BusinessForm from '../components/BusinessForm.vue'
import PageState from '../components/PageState.vue'
import MeetingAudienceControls from '../components/MeetingAudienceControls.vue'
import MeetingMemberTable from '../components/MeetingMemberTable.vue'
import MeetingTimeFields from '../components/MeetingTimeFields.vue'
import MeetingLocation from '../components/MeetingLocation.vue'
import MeetingRecorderField from '../components/MeetingRecorderField.vue'
import {useMeetingAudience} from '../meetingAudience'
const {data,loading,error}=usePage(),ranges=ref([]),free=ref({}),duration=ref(60),deadline=ref('')
const guests=ref([])
const {meetingType,directionId,crossDirections,roster,showAll,visibleUsers,applyAudience,selectCohort}=useMeetingAudience(data)
let sequence=0
watch(data,d=>{if(!d)return;ranges.value=(d.ranges||[{date:'',start:'14:00',end:'17:00'}]).map(r=>({...r,key:sequence++}));duration.value=d.round?.duration_minutes||60;deadline.value=d.round?.deadline?.slice(0,16)||'';free.value=d.own_answer||{}})
const settingsAction=computed(()=>data.value?.meeting?`/meetings/${data.value.meeting.id}/round`:'/meetings/collect')

function check(date,time,checked){const set=new Set(free.value[date]||[]);checked?set.add(time):set.delete(time);free.value[date]=[...set].sort()}
const busyLabels={course:'课程冲突',travel:'出差',other:'其他日程',meeting:'其他必到组会'}
const manualStart=ref(''),manualEnd=ref('')
const manualMinutes=computed(()=>{const n=(new Date(manualEnd.value)-new Date(manualStart.value))/60000;return Number.isFinite(n)&&n>0?n:null})
const manualMissing=computed(()=>data.value?.people.filter(p=>p.required&&data.value.result.unfilled.includes(p.user_id))||[])
const manualSummary=computed(()=>`必到未填写${manualMissing.value.length}人；原征集${data.value?.round?.duration_minutes}分钟，拟发布${manualMinutes.value??'待填写'}分钟。确认已经线下协调并按此发布？`)
const labels={available:'可到',conflict:'有冲突',unfilled:'未填写'}
</script>
<template><PageState :loading="loading" :error="error"/><template v-if="data"><div class="page-heading"><h1>{{data.meeting?data.meeting.title+' · 排期':'发起空闲征集'}}</h1><router-link class="text-link" :to="data.meeting?'/meetings/'+data.meeting.id:'/meetings'">{{data.meeting?'组会详情':'组会安排'}}</router-link></div>
<section v-if="!data.meeting || (data.can_manage && data.meeting.status==='collecting')" class="card"><details :open="!data.meeting"><summary>{{data.meeting?'调整征集范围或名单（更新后重新填写）':'征集设置'}}</summary><BusinessForm :action="settingsAction" class="form-stack spaced" error-dialog><input v-if="data.round" type="hidden" name="round_id" :value="data.round.id"><MeetingAudienceControls v-model:type="meetingType" v-model:direction-id="directionId" v-model:cross-directions="crossDirections" :directions="data.directions" :users="data.users" @change="applyAudience"/><div v-if="!data.meeting" class="form-grid"><label>组会名称<input name="title" required maxlength="120"></label><MeetingLocation :locations="data.locations"/></div><div class="form-grid"><label>会议时长（分钟）<input name="duration_minutes" type="number" min="30" max="480" step="30" v-model="duration" required></label><label>填写截止<input name="deadline" type="datetime-local" v-model="deadline" required></label></div><input type="hidden" name="ranges" :value="JSON.stringify(ranges.map(({date,start,end})=>({date,start,end})))"><div v-for="r in ranges" :key="r.key" class="form-grid"><label>候选日期<input type="date" v-model="r.date" required></label><label>开始<input type="time" step="1800" v-model="r.start" required></label><label>结束<input type="time" step="1800" v-model="r.end" required></label><button type="button" class="button secondary small" :disabled="ranges.length===1" @click="ranges=ranges.filter(x=>x.key!==r.key)">移除范围</button></div><button type="button" class="button secondary small" :disabled="ranges.length>=50" @click="ranges.push({key:sequence++,date:'',start:'14:00',end:'17:00'})">添加日期范围</button><p class="muted">时间按30分钟划分，截止时间须在最早候选之前。调整设置后旧答卷不用于当前计算。</p><label v-if="meetingType!=='all'" class="checkbox-line"><input type="checkbox" v-model="showAll">显示其他方向成员</label><MeetingMemberTable :users="visibleUsers" :roster="roster" :all="meetingType==='all'" :cohorts="meetingType==='direction'" @cohort="selectCohort"/><MeetingRecorderField :users="data.users" :roster="roster" :organizer-id="data.meeting?.organizer_id||state.user.id" :selected-id="data.meeting?.recorder_id"/><div v-if="!data.meeting"><div class="section-heading"><h3>校外专家（选填）</h3><button type="button" class="button secondary small" :disabled="guests.length>=10" @click="guests.push({key:sequence++,name:'',affiliation:''})">添加专家</button></div><p class="muted">专家时间在线下确认，不宣称已纳入本轮算法可到人数。</p><div v-for="guest in guests" :key="guest.key" class="form-grid"><label>姓名<input name="guest_name" v-model="guest.name" required maxlength="80"></label><label>单位<input name="guest_affiliation" v-model="guest.affiliation" maxlength="120"></label><button type="button" class="button secondary" @click="guests=guests.filter(g=>g.key!==guest.key)">移除</button></div></div><button class="button">{{data.meeting?'更新征集并重置当前答卷':'创建空闲征集'}}</button></BusinessForm></details></section>
<template v-if="data.meeting"><p v-if="data.result.roster_changes?.length" class="notice warning spaced">全组名单已变化：{{data.result.roster_changes.map(p=>p.name+'（'+p.change+'）').join('、')}}。请更新征集名单，重新填写空闲后发布。</p><p v-if="data.result.excluded?.length" class="notice warning spaced">名单中有休学或离组成员：{{data.result.excluded.map(p=>p.name).join('、')}}。请先调整征集名单，再重新计算和发布。</p><div class="notice spaced">本轮 #{{data.round.id}} · 已填 {{data.submitted}}/{{data.people.length}} · 截止 {{data.round.deadline.replace('T',' ')}}。{{data.meeting.status==='collecting'?'尚未发布正式安排。':'已发布，当前答卷只读。'}}</div>
<section class="card spaced">
  <h2>我的空闲时间</h2>
  <details v-if="data.can_answer" :open="data.own_answer === null">
    <summary>{{ data.own_answer === null ? '填写本轮空闲时间' : '已提交 · 查看或修改' }}</summary>
    <BusinessForm :action="`/meetings/${data.meeting.id}/availability`" class="form-stack spaced">
      <input type="hidden" name="round_id" :value="data.round.id">
      <input type="hidden" name="free_slots" :value="JSON.stringify(free)">
      <div v-for="(times, date) in data.slots" :key="date">
        <h3>{{ date }}</h3>
        <div class="slot-grid">
          <label v-for="time in times" :key="time" class="checkbox-line">
            <input type="checkbox" :checked="free[date]?.includes(time) || false" @change="check(date, time, $event.target.checked)">{{ time }} 起30分钟
          </label>
        </div>
      </div>
      <p class="muted">请先在“我的日程”上传课程或登记出差；已登记冲突优先于本轮空闲填写。只勾选能参加的时间。不勾选也提交，表示已填写但没有空闲；未提交则标为未填写。</p>
      <button class="button">{{ data.own_answer === null ? '提交本轮空闲' : '保存修改' }}</button>
    </BusinessForm>
  </details>
  <p v-else class="muted">非本场成员、已截止或已发布时不可修改；本轮记录状态：{{data.own_answer===null?'未提交':'已提交'}}。</p>
</section>
<section class="card spaced"><div class="section-heading"><h2>{{data.result.formal.length?'正式候选':'待协调时段'}}</h2><button class="button secondary small" @click="state.revision++">重新计算</button></div><p class="muted">正式候选必须满足全部必到人员全程可到。没有正式候选时最多列出3项协调信息，不能直接当作正式安排。</p><div class="table-wrap"><table><thead><tr><th>日期/时间</th><th>确认可到</th><th>必到情况</th><th>操作</th></tr></thead><tbody><tr v-for="w in (data.result.formal.length?data.result.formal:data.result.coordination)" :key="w.date+w.start"><td>{{w.date}} {{w.start}}—{{w.end}}</td><td>{{w.available_count}}/{{data.people.length}}<p v-for="c in w.meeting_warnings||[]" :key="c.meeting_id+'-'+c.user_id" class="muted">受邀重叠：{{c.name}} · <router-link :to="'/meetings/'+c.meeting_id">{{c.title}}</router-link></p></td><td><div v-for="p in data.people.filter(p=>p.required)" :key="p.user_id">{{p.name}}：{{labels[w.states?.[p.user_id]] || (w.required_conflicts.includes(p.user_id)?'有冲突':w.required_unfilled.includes(p.user_id)?'未填写':'可到')}}<span v-if="w.busy_reasons?.[p.user_id]?.length" class="muted">（{{w.busy_reasons[p.user_id].map(k=>busyLabels[k]).join('、')}}）</span></div></td><td><BusinessForm v-if="data.can_manage && data.meeting.status==='collecting' && data.result.formal.length" :action="`/meetings/${data.meeting.id}/publish-candidate`"><input type="hidden" name="round_id" :value="data.round.id"><input type="hidden" name="date" :value="w.date"><input type="hidden" name="start" :value="w.start"><label class="checkbox-line"><input type="checkbox" name="confirmed" value="yes" required>已确认必到人员及线下专家时间</label><button class="button small" :disabled="!data.can_publish">复核并发布</button></BusinessForm><span v-else>待协调</span></td></tr></tbody></table></div><p v-if="!data.result.formal.length && !data.result.coordination.length" class="empty">没有足够长的候选窗口，请调整范围或时长。</p><p v-if="!data.can_publish && !data.result.roster_changes?.length && !data.result.excluded?.length" class="hint">全员填完或截止后才可发布正式候选。</p></section>
<section v-if="data.can_manage && data.meeting.status==='collecting'" class="card spaced"><details><summary>线下协调后手工确认时间</summary><BusinessForm :action="`/meetings/${data.meeting.id}/manual-publish`" :confirm="manualSummary" class="form-stack spaced" error-dialog><input type="hidden" name="round_id" :value="data.round.id"><MeetingTimeFields v-model:start="manualStart" v-model:end="manualEnd"/><div class="notice"><p>必到未填写：{{manualMissing.length}}人{{manualMissing.length?'（'+manualMissing.map(p=>p.name).join('、')+'）':''}}</p><p>原征集{{data.round.duration_minutes}}分钟；拟发布{{manualMinutes??'待填写'}}分钟<span v-if="manualMinutes && manualMinutes!==data.round.duration_minutes">（时长不一致）</span></p></div><label>线下协调原因<textarea name="coordination_reason" required maxlength="2000" rows="3"></textarea></label><label class="checkbox-line"><input type="checkbox" name="coordination_confirmed" value="yes" required>已核对未填写人员和时长差异，按线下协调结果发布</label><label class="checkbox-line"><input type="checkbox" name="confirmed" value="yes" required>已在线下确认导师、必到人员及专家时间</label><button class="button secondary">按人工协调发布</button></BusinessForm></details></section>
</template></template></template>
