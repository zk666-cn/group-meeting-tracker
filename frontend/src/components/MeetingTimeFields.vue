<script setup>
import {ref,watch} from 'vue'
const props=defineProps({start:{type:String,default:''},end:{type:String,default:''}})
const emit=defineEmits(['update:start','update:end'])
const day=ref(''),startTime=ref('14:00'),endTime=ref('15:00'),endInput=ref(null)
watch(()=>[props.start,props.end],([start,end])=>{
  if(start){day.value=start.slice(0,10);startTime.value=start.slice(11,16)}
  if(end){day.value=end.slice(0,10);endTime.value=end.slice(11,16)}
},{immediate:true})
watch([day,startTime,endTime],()=>{
  emit('update:start',day.value&&startTime.value?`${day.value}T${startTime.value}`:'')
  emit('update:end',day.value&&endTime.value?`${day.value}T${endTime.value}`:'')
  const minutes=s=>Number(s.slice(0,2))*60+Number(s.slice(3))
  const length=minutes(endTime.value)-minutes(startTime.value)
  endInput.value?.setCustomValidity(length<=0?'结束时刻须晚于开始时刻。':length>480?'单场组会最长8小时。':'')
})
</script>
<template><div class="form-grid meeting-time-fields"><label>组会日期<input type="date" v-model="day" required></label><label>开始时刻<input type="time" v-model="startTime" required></label><label>结束时刻<input ref="endInput" type="time" v-model="endTime" :min="startTime" required></label><input type="hidden" name="start_at" :value="start"><input type="hidden" name="end_at" :value="end"></div></template>
<style scoped>.meeting-time-fields{grid-template-columns:minmax(180px,1.4fr) repeat(2,minmax(120px,1fr))}@media(max-width:620px){.meeting-time-fields{grid-template-columns:1fr}}</style>
