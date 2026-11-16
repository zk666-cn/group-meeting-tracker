import {ref,computed,watch} from 'vue'
import {state} from './api'

export function useMeetingAudience(data){
  const meetingType=ref('cross'),directionId=ref(''),crossDirections=ref([]),roster=ref({}),showAll=ref(false)
  function applyAudience(){
    if(!data.value)return
    for(const u of data.value.users){
      const chosen=meetingType.value==='all'||u.id===state.user.id||(meetingType.value==='direction'?!!directionId.value&&u.direction_id===Number(directionId.value):crossDirections.value.map(Number).includes(u.direction_id))
      roster.value[u.id]={invited:chosen,required:meetingType.value==='all'||u.id===state.user.id,reporter:false,ppt_required:false}
    }
  }
  function selectCohort(level){
    applyAudience()
    for(const u of data.value?.users||[]){
      const row=roster.value[u.id]
      if(u.role==='student' && u.id!==state.user.id){
        row.invited=u.direction_id===Number(directionId.value)&&(level==='graduate'?['博士','硕士'].includes(u.study_level):u.study_level==='本科生')
        if(!row.invited){row.required=false;row.reporter=false;row.ppt_required=false}
      }
    }
  }
  watch(data,d=>{
    if(!d)return
    directionId.value=d.meeting?.direction_id||d.default_direction_id||''
    meetingType.value=d.meeting?.meeting_type||(directionId.value?'direction':'cross')
    crossDirections.value=d.meeting?.direction_ids||[];roster.value={}
    applyAudience()
    if(d.meeting){for(const u of d.users){const p=d.people?.find(p=>p.user_id===u.id);roster.value[u.id]={invited:meetingType.value==='all'||!!p,required:meetingType.value==='all'||!!p?.required,reporter:!!p?.reporter,ppt_required:!!p?.ppt_required}}}
  })
  const visibleUsers=computed(()=>data.value?.users.filter(u=>data.value.meeting||meetingType.value==='all'||showAll.value||meetingType.value==='cross'&&!crossDirections.value.length||meetingType.value==='direction'&&!directionId.value||meetingType.value==='direction'&&u.direction_id===Number(directionId.value)||meetingType.value==='cross'&&crossDirections.value.map(Number).includes(u.direction_id)||u.role==='teacher'&&u.mentor_type==='primary'||u.id===state.user.id||roster.value[u.id]?.invited)||[])
  return {meetingType,directionId,crossDirections,roster,showAll,visibleUsers,applyAudience,selectCohort}
}
