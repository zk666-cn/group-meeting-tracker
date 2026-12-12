<script setup>
import {ref} from 'vue'
import {request, stamp} from '../api'
const props=defineProps({data:Object})
const dialog=ref(null), person=ref(null), result=ref(null), error=ref('')
const status={pending:'待开始',active:'进行中',review:'待验收',done:'已完成'}
let version=0
async function show(p){
  const current=++version
  person.value=p
  result.value=null
  error.value=''
  dialog.value.showModal()
  try{
    const response=await request('/api/meetings/'+props.data.meeting.id+'/previous/'+p.user_id)
    if(version===current) result.value=response
  }catch(e){if(version===current)error.value=e.message}
}
</script>
<template>
<section v-if="data.materials.length" class="card spaced">
  <h2>本场汇报人</h2>
  <div v-for="p in data.materials" :key="p.user_id" class="speaker">
    <strong>{{p.name}}</strong>
    <a v-if="p.report_id" class="text-link" :href="'/reports/'+p.report_id" target="_blank" rel="noopener">本次汇报</a>
    <span v-else class="muted">尚未提交汇报</span>
    <button type="button" class="button secondary small" @click="show(p)">上次进展</button>
  </div>
  <dialog ref="dialog" aria-labelledby="previous-heading" @click.self="dialog.close()">
    <div class="sheet">
      <div class="section-heading"><h2 id="previous-heading">{{person?.name}} · 上次进展</h2>
        <button type="button" class="text-link" @click="dialog.close()">关闭</button>
      </div>
      <p v-if="error" role="alert">{{error}}</p>
      <p v-else-if="!result" role="status">正在查询…</p>
      <p v-else-if="!result.report">该同学此前没有已结束组会的汇报。</p>
      <template v-else>
        <p class="muted">{{stamp(result.report.start_at)}} · {{result.report.meeting_title}}</p>
        <h3>{{result.report.title}}</h3>
        <p>{{result.report.progress}}</p>
        <div class="links">
          <a :href="'/reports/'+result.report.id" target="_blank" rel="noopener">查看原汇报</a>
          <a v-if="result.report.ppt_id" :href="'/attachments/'+result.report.ppt_id+'/download'">下载上次 PPT</a>
        </div>
        <article v-for="(item,i) in result.items" :key="i">
          <div class="section-heading"><h3>{{item.title||'导师点评'}}</h3>
            <span v-if="item.id" class="badge" :class="{done:item.status==='done'}">{{status[item.status]}}</span>
          </div>
          <dl>
            <dt>{{item.teacher}}点评</dt><dd>{{item.advice}}</dd>
            <template v-if="item.id">
              <dt>事项要求</dt><dd>{{item.requirement}}</dd>
              <dt>提交结果</dt><dd>{{item.result||'尚未提交'}} <a v-if="item.attachment_id" :href="'/attachments/'+item.attachment_id+'/download'">{{item.original_name}}</a></dd>
              <template v-if="item.decision"><dt>{{item.decision==='approve'?'验收意见':'退回原因'}}</dt><dd>{{item.review||'已通过'}}</dd></template>
            </template>
          </dl>
          <a v-if="item.id" :href="'/tasks/'+item.id" target="_blank" rel="noopener">查看处理记录</a>
        </article>
        <p v-if="!result.items.length" class="muted">上次汇报暂无导师点评和跟进事项。</p>
      </template>
    </div>
  </dialog>
</section>
</template>
<style scoped>
.speaker,.links{display:flex;gap:16px;align-items:center;flex-wrap:wrap}
.speaker{margin-top:12px}.speaker strong{margin-right:auto}
dialog{padding:0;margin:auto;width:min(620px,94vw);max-height:85vh;overflow:auto;background:white;border:0;border-top:4px solid var(--primary);color:inherit}
dialog::backdrop{background:#16101066}
.sheet{padding:22px 26px;overflow-wrap:anywhere}
article{border-top:1px solid var(--line);margin-top:20px;padding-top:18px}
dl{display:grid;grid-template-columns:5em 1fr;gap:12px;line-height:1.7}
dt{color:#766864}dd{margin:0;white-space:pre-line}
p{line-height:1.7;white-space:pre-line}
a{color:var(--primary);font-size:14px}
</style>
