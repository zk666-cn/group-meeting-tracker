<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { request, state, session } from '../api'
const props = defineProps({ action: { type: String, required: true }, confirm: String })
const router = useRouter(), busy = ref(false), error = ref(''), loginUrl = ref('')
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
  } finally { busy.value = false; state.pending-- }
}
</script>
<template>
  <form method="post" :action="action" @submit.prevent="submit" :aria-busy="busy" autocomplete="on">
    <input type="hidden" name="csrf_token" :value="state.csrf">
    <div v-if="error" class="notice error form-feedback" role="alert">{{ error }} <a v-if="loginUrl" :href="loginUrl" target="_blank" rel="noopener">打开登录页</a></div>
    <fieldset :disabled="busy || state.pending > 0"><slot :busy="busy" /></fieldset>
  </form>
</template>
