<script setup>
import {computed} from 'vue'
const props=defineProps({oldItems:{type:Array,default:()=>[]},newItems:{type:Array,default:()=>[]}})
const rows=computed(()=>[...new Set([...props.oldItems,...props.newItems].map(r=>r.label))].map(label=>({label,before:props.oldItems.find(r=>r.label===label)?.value||'未登记',after:props.newItems.find(r=>r.label===label)?.value||'未登记'})))
</script>
<template><dl class="audit-values"><div v-for="row in rows" :key="row.label"><dt>{{row.label}}</dt><dd><span>{{row.before}}</span><span class="audit-arrow" aria-label="改为">→</span><strong>{{row.after}}</strong></dd></div></dl></template>
<style scoped>.audit-values{margin:12px 0 0;font-size:13px;display:grid;gap:8px}.audit-values>div{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}dt{min-width:55px;color:var(--muted)}dd{margin:0;display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;min-width:0;overflow-wrap:anywhere;white-space:pre-wrap}.audit-arrow{color:var(--muted)}strong{font-weight:500}</style>
