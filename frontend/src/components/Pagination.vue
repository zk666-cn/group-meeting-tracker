<script setup>
import {computed} from 'vue'
import UiIcon from './UiIcon.vue'
const props=defineProps({page:Number,pageSize:Number,total:Number})
const emit=defineEmits(['page','size'])
const pages=computed(()=>Math.max(1,Math.ceil(props.total/props.pageSize)))
</script>
<template><nav class="pagination" aria-label="分页"><span class="pagination-total">共 {{total}} 条</span><label>每页<select :value="pageSize" aria-label="每页条数" @change="emit('size',Number($event.target.value))"><option :value="10">10 条</option><option :value="20">20 条</option><option :value="50">50 条</option></select></label><div class="pagination-buttons"><button type="button" class="button secondary small" :disabled="page<=1" aria-label="上一页" @click="emit('page',page-1)"><UiIcon name="left" :size="15"/>上一页</button><span class="page-number">{{page}} / {{pages}}</span><button type="button" class="button secondary small" :disabled="page>=pages" aria-label="下一页" @click="emit('page',page+1)">下一页<UiIcon name="right" :size="15"/></button></div></nav></template>
<style scoped>
.pagination{display:flex;align-items:center;justify-content:flex-end;gap:16px;flex-wrap:wrap;padding:14px 0 0;border-top:1px solid var(--line);font-size:12px;color:var(--muted)}
.pagination-total{margin-right:auto}.pagination label,.pagination-buttons{display:flex;align-items:center;gap:8px}.pagination select{display:inline-block;width:auto;padding:4px 6px;font-size:12px}.page-number{min-width:44px;text-align:center;font-variant-numeric:tabular-nums}.button:disabled{opacity:.45;cursor:default}
</style>
