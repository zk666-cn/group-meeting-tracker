<script setup>
import {computed} from 'vue'
import DonutChart from './DonutChart.vue'
const props=defineProps({summary:Object})
const members=computed(()=>[
  {label:'教师',value:props.summary.members.teachers,color:'#842128'},
  {label:'博士生',value:props.summary.members.doctoral,color:'#305f7b'},
  {label:'硕士生',value:props.summary.members.masters,color:'#376a60'},
  {label:'本科生',value:props.summary.members.undergraduates,color:'#b77a31'}
])
const papers=computed(()=>[
  {label:'已发表',value:props.summary.papers.published,color:'#376a60'},
  {label:'在投',value:props.summary.papers.submitted,color:'#305f7b'},
  {label:'在写',value:props.summary.papers.writing,color:'#b77a31'}
])
</script>
<template><div class="teacher-overview" aria-label="课题组状态仪表盘">
  <div class="chart-panels"><section class="card chart-card"><div class="chart-heading"><h2>成员构成</h2><span>当前在组</span></div><DonutChart :items="members" label="在组成员" unit="人"/></section>
  <section class="card chart-card"><div class="chart-heading"><h2>论文进展</h2><span>学生自填</span></div><DonutChart :items="papers" label="论文记录" unit="篇"/></section></div>
  <section class="card attention-card"><h2>需要关注</h2><div class="attention-items"><div><span class="attention-dot leave"/><span>待审批请假</span><strong>{{summary.pending_leaves}}<small>条</small></strong></div><div><span class="attention-dot material"/><span>待补材料</span><strong>{{summary.missing_materials}}<small>人次</small></strong></div><div><span class="attention-dot schedule"/><span>正在排期</span><strong>{{summary.meetings.collecting||0}}<small>场</small></strong></div></div></section>
</div></template>
<style scoped>
.teacher-overview{display:grid;gap:18px;min-width:0}.chart-panels{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}.chart-card{padding:20px 18px}.chart-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:15px}.chart-heading h2,.attention-card h2{font-size:16px;margin:0}.chart-heading>span{font-size:10px;color:var(--muted)}.attention-card{display:flex;align-items:center;gap:24px;padding:17px 20px}.attention-card h2{white-space:nowrap;font-size:14px}.attention-items{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px;flex:1}.attention-items>div{display:flex;align-items:center;gap:7px;min-width:0;font-size:12px}.attention-items strong{margin-left:auto;font-size:21px;color:var(--primary);font-weight:500;white-space:nowrap;font-variant-numeric:tabular-nums}.attention-items small{font-size:10px;color:var(--muted);font-weight:400;margin-left:4px}.attention-dot{width:5px;height:5px;border-radius:50%;flex-shrink:0}.leave{background:#842128}.material{background:#b77a31}.schedule{background:#305f7b}
@media(max-width:1280px){.chart-panels{grid-template-columns:1fr}.attention-card{display:block}.attention-items{margin-top:14px;gap:14px}.attention-items>div{flex-wrap:wrap}.attention-items strong{width:100%;margin-left:12px}}
@media(max-width:620px){.chart-card{padding:18px 14px}.attention-card{padding:17px 16px}.attention-items{gap:12px}.attention-items>div{font-size:11px}.attention-dot{display:none}.attention-items strong{margin-left:0}}
</style>
