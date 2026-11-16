<script setup>
import {watch,onBeforeUnmount} from 'vue'
import {state} from '../api'
let timer
watch(()=>state.messages, messages=>{
  clearTimeout(timer)
  if(messages.some(([category])=>category!=='error')) {
    timer=setTimeout(()=>{state.messages=state.messages.filter(([category])=>category==='error')},4000)
  }
},{immediate:true})
onBeforeUnmount(()=>clearTimeout(timer))
const dismiss=index=>{state.messages=state.messages.filter((_,i)=>i!==index)}
</script>
<template>
  <div v-for="([category,message],i) in state.messages" :key="i" class="notice flash-message" :class="category" :role="category==='error'?'alert':'status'">
    <span>{{message}}</span><button type="button" class="message-close" aria-label="关闭提示" @click="dismiss(i)">×</button>
  </div>
</template>
<style scoped>
.flash-message {display:flex;align-items:flex-start;gap:12px;max-width:100%;width:100%}
.flash-message span {flex:1;min-width:0;overflow-wrap:anywhere}
.message-close {flex-shrink:0;border:0;background:transparent;color:inherit;padding:0 3px;cursor:pointer;font-size:18px;line-height:1.2}
</style>
