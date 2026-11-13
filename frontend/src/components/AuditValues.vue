<script setup>
defineProps({oldValue:String,newValue:String})
const readable=value=>{
  try{return JSON.stringify(JSON.parse(value),null,2)}catch{return value}
}
</script>
<template>
  <dl class="audit-values">
    <div><dt>原值</dt><dd><pre>{{readable(oldValue)}}</pre></dd></div>
    <div><dt>新值</dt><dd><pre>{{readable(newValue)}}</pre></dd></div>
  </dl>
</template>
<style scoped>
.audit-values { margin:12px 0 0; font-size:12px; }
.audit-values > div + div { margin-top:12px; }
dt { color:var(--muted); margin-bottom:4px; }
dd { margin:0; min-width:0; }
pre { margin:0; max-width:100%; white-space:pre-wrap; overflow-wrap:anywhere; font:inherit; }
</style>
