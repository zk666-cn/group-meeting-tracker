<script setup>
import {computed,useId} from 'vue'
const props=defineProps({locations:{type:Array,default:()=>[]}})
const listId=useId()
const choices=computed(()=>[...new Set(['科研楼302讨论室','科研楼210研讨室','线上会议',...props.locations])])
</script>
<template><label>地点<input name="location" :list="listId" required maxlength="120" placeholder="选择常用地点或直接输入"><datalist :id="listId"><option v-for="place in choices" :key="place" :value="place"/></datalist></label></template>
