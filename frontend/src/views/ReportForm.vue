<script setup>
import { reactive, watch } from 'vue'
import { usePage } from '../api'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
import LiteratureEditor from '../components/LiteratureEditor.vue'
const { data, loading, error } = usePage()
const fields = reactive({title:'',abstract:'',progress:'',problems:'',next_plan:'',shared:false})
watch(data, value => { if (value) for (const key of Object.keys(fields)) fields[key] = key === 'shared' ? !!value.report?.[key] : value.report?.[key] || '' })
const sections = [['abstract','摘要'],['progress','本次进展'],['problems','遇到的问题'],['next_plan','下一步计划']]
</script>
<template>
  <PageState :loading="loading" :error="error" />
  <template v-if="data"><div class="page-heading"><div><h1>{{ data.report ? '修改汇报' : '提交汇报' }}</h1><p class="muted">{{ data.meeting.title }} · 组会结束后材料锁定。</p></div></div>
    <BusinessForm :action="`/meetings/${data.meeting.id}/report`" enctype="multipart/form-data" class="card form-stack narrow">
      <label>汇报题目<input name="title" maxlength="160" required v-model="fields.title"></label>
      <label v-for="[key,label] in sections" :key="key">{{ label }}<span v-if="key === 'progress'" class="muted"> · 必填</span><textarea :name="key" :rows="key === 'progress' ? 4 : 3" maxlength="10000" :required="key === 'progress'" v-model="fields[key]"></textarea></label>
      <label>PPT 附件<input type="file" name="ppt" accept=".pptx"><small>仅支持 PPTX，单个文件不超过 20 MiB；不选文件时保留原附件。</small></label><p v-if="data.attachment" class="hint">当前文件：{{ data.attachment.original_name }}</p>
      <label class="checkbox-line"><input type="checkbox" name="shared" value="yes" v-model="fields.shared">将本次汇报及 PPT 共享给组内成员</label><p class="hint">未共享资料仅本人、教师及当前小导师可看；个人点评和事项结果仍仅本人及教师可看。</p>
      <LiteratureEditor :initial="data.literature"/>
      <div class="form-actions"><button class="button">保存汇报</button></div>
    </BusinessForm>
  </template>
</template>
