<script setup>
import {computed,ref,watch} from 'vue'
const props=defineProps({users:Array,roster:Object,organizerId:Number,selectedId:Number})
const choice=ref('');let initialized=false
const candidates=computed(()=>(props.users||[]).filter(u=>u.role==='student'&&['博士','硕士'].includes(u.study_level)&&props.roster?.[u.id]?.invited))
watch([candidates,()=>props.selectedId],([users])=>{
 if(!initialized&&users.length){choice.value=String(props.selectedId||users.find(u=>u.id===props.organizerId&&u.study_level==='博士')?.id||'');initialized=true}
 if(choice.value&&!users.some(u=>String(u.id)===choice.value))choice.value=''
},{immediate:true})
</script>
<template><label>本场记录人<select name="recorder_id" v-model="choice"><option value="">暂不指定</option><option v-for="u in candidates" :key="u.id" :value="String(u.id)">{{u.name}} · {{u.study_level}}生</option></select><small>从参会博士、硕士中指定，可在会务页调整。</small></label></template>
