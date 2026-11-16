<script setup>
import { ref, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { request, state, session } from '../api'
const props = defineProps({ action: { type: String, required: true }, confirm: String, errorDialog:Boolean })
const router = useRouter(), busy = ref(false), error = ref(''), loginUrl = ref('')
const feedback = ref(null)
const errorModal = ref(null)
async function submit(event) {
  if (state.pending > 0 || busy.value || (props.confirm && !window.confirm(props.confirm))) return
  const form = event.currentTarget, body = new FormData(form)
  body.set('csrf_token', state.csrf)
  if (event.submitter?.name) body.set(event.submitter.name, event.submitter.value)
  error.value = ''; loginUrl.value = ''; busy.value = true; state.pending++
  try {
    const result = await request((import.meta.env.DEV ? '/backend' : '') + props.action, { method: 'POST', body, headers: { 'X-Form-Submit': 'fetch' } })
    if (!result.redirect) throw new Error(result.data?.error || result.messages?.find(x => x[0] === 'error')?.[1] || '提交未完成，请检查填写内容。')
    const target = new URL(result.redirect, location.origin)
    if (target.origin !== location.origin) throw new Error('跳转地址无效。')
    await session()
    if (router.currentRoute.value.fullPath === target.pathname + target.search) state.revision++
    else await router.push(target.pathname + target.search)
  } catch (e) {
    error.value = e.message
    loginUrl.value = e.loginUrl ? '/login' : ''
  } finally {
    busy.value = false; state.pending--
    await nextTick()
    if(error.value && feedback.value?.isConnected){
      let parent=feedback.value.parentElement
      while(parent){if(parent.tagName==='DETAILS')parent.open=true;parent=parent.parentElement}
      feedback.value.scrollIntoView({block:'center'})
      feedback.value.focus({preventScroll:true})
      if(props.errorDialog && !errorModal.value?.open)errorModal.value?.showModal()
    }
  }
}
</script>
<template>
  <form method="post" :action="action" @submit.prevent="submit" :aria-busy="busy" autocomplete="on">
    <input type="hidden" name="csrf_token" :value="state.csrf">
    <div v-if="error" ref="feedback" tabindex="-1" class="notice error form-feedback" role="alert">{{ error }} <a v-if="loginUrl" :href="loginUrl" target="_blank" rel="noopener">打开登录页</a></div>
    <dialog v-if="errorDialog" ref="errorModal" class="feedback-dialog" aria-label="提交未完成"><h2>请检查填写内容</h2><p>{{error}}</p><button type="button" class="button" @click="errorModal.close()">返回修改</button></dialog>
    <fieldset :disabled="busy || state.pending > 0"><slot :busy="busy" /></fieldset>
  </form>
</template>
<style scoped>.feedback-dialog{width:min(420px,calc(100% - 32px));padding:26px;border:1px solid var(--line);border-top:3px solid var(--primary);background:#fff;color:var(--ink)}.feedback-dialog::backdrop{background:rgba(0,0,0,.35)}.feedback-dialog h2{font-size:19px}.feedback-dialog p{line-height:1.8;margin:18px 0;overflow-wrap:anywhere}</style>
