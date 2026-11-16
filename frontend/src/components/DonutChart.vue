<script setup>
import {computed,ref} from 'vue'
const props=defineProps({items:Array,label:String,unit:{type:String,default:'人'}})
const hovered=ref(-1),selected=ref(-1)
const total=computed(()=>(props.items||[]).reduce((sum,item)=>sum+Number(item.value||0),0))
const segments=computed(()=>{
  let offset=0
  return (props.items||[]).map(item=>{
    const percent=total.value?Number(item.value||0)/total.value*100:0
    const result={...item,percent,offset,length:Math.max(0,percent-(percent<100?.8:0))}
    offset+=percent;return result
  })
})
const activeIndex=computed(()=>hovered.value>=0?hovered.value:selected.value)
const active=computed(()=>segments.value[activeIndex.value])
const description=computed(()=>`${props.label}，共${total.value}${props.unit}。`+segments.value.map(s=>`${s.label}${s.value}${props.unit}`).join('，'))
</script>
<template><div class="donut-chart">
  <div class="donut-frame" :aria-label="description" role="img">
    <svg viewBox="0 0 144 144" aria-hidden="true"><circle cx="72" cy="72" r="52" fill="none" stroke="#eee9e6" stroke-width="18"/>
      <template v-for="(segment,i) in segments" :key="segment.label"><circle v-if="segment.value>0" class="donut-segment" cx="72" cy="72" r="52" fill="none" :stroke="segment.color" :stroke-width="activeIndex===i?21:18" pathLength="100" :stroke-dasharray="`${segment.length} ${100-segment.length}`" :stroke-dashoffset="-segment.offset" transform="rotate(-90 72 72)" :opacity="activeIndex<0||activeIndex===i?1:.28" @mouseenter="hovered=i" @mouseleave="hovered=-1"><title>{{segment.label}}：{{segment.value}}{{unit}}（{{segment.percent.toFixed(1)}}%）</title></circle></template>
    </svg>
    <div class="donut-center"><strong>{{active?active.value:total}}<small>{{unit}}</small></strong><span>{{active?active.label:label}}</span><small class="donut-share">{{active?active.percent.toFixed(1)+'%':total?'':'暂无数据'}}</small></div>
  </div>
  <ul class="chart-legend"><li v-for="(segment,i) in segments" :key="segment.label"><button type="button" :aria-pressed="selected===i" :aria-label="`${segment.label}，${segment.value}${unit}，占${segment.percent.toFixed(1)}%`" :data-chart-label="segment.label" :data-chart-value="segment.value" @mouseenter="hovered=i" @mouseleave="hovered=-1" @focus="hovered=i" @blur="hovered=-1" @click="selected=selected===i?-1:i"><span class="legend-dot" :style="{background:segment.color}"/><span class="legend-label">{{segment.label}}</span><strong>{{segment.value}}<small>{{unit}}</small></strong><span class="legend-share">{{segment.percent.toFixed(1)}}%</span></button></li></ul>
</div></template>
<style scoped>
.donut-chart{display:grid;grid-template-columns:152px minmax(0,1fr);gap:12px;align-items:center;min-width:0}.donut-frame{position:relative;width:152px;height:152px}.donut-frame svg{display:block;width:100%;height:100%;overflow:visible}.donut-segment{transition:opacity .16s,stroke-width .16s}.donut-center{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;pointer-events:none;gap:3px}.donut-center strong{font-size:30px;color:var(--ink);line-height:1.1;font-weight:600;font-variant-numeric:tabular-nums}.donut-center strong small{font-size:11px;font-weight:400;margin-left:3px;color:var(--muted)}.donut-center>span{font-size:11px;color:var(--muted)}.donut-share{font-size:10px;min-height:13px;color:var(--muted)}.chart-legend{list-style:none;margin:0;padding:0;min-width:0}.chart-legend li+li{margin-top:5px}.chart-legend button{display:flex;align-items:center;gap:7px;width:100%;padding:6px 2px;background:#fff;border:0;text-align:left;font:inherit;font-size:12px;cursor:pointer;border-radius:2px}.chart-legend button:focus-visible{outline:2px solid var(--primary);outline-offset:2px}.legend-dot{width:7px;height:7px;border-radius:50%;flex-shrink:0}.legend-label{flex:1;white-space:nowrap}.chart-legend strong{font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}.chart-legend strong small{font-weight:400;font-size:10px;color:var(--muted);margin-left:2px}.legend-share{width:41px;text-align:right;color:var(--muted);font-size:10px;font-variant-numeric:tabular-nums}
@media(max-width:620px){.donut-chart{grid-template-columns:128px minmax(0,1fr);gap:8px}.donut-frame{width:128px;height:128px}.chart-legend button{gap:5px;font-size:11px}.legend-share{width:35px;font-size:9px}.donut-center strong{font-size:26px}}
@media(prefers-reduced-motion:reduce){.donut-segment{transition:none}}
</style>
