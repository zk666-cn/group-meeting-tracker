import { reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

export const state = reactive({ user: null, csrf: '', today: '', messages: [], revision: 0, pending: 0, simulation: null, unread: 0 })
export async function request(path, options = {}) {
  let response
  try {
    response = await fetch(path, { credentials: 'same-origin', ...options,
      headers: { 'X-Client': 'vue', 'Accept': 'application/json', ...options.headers } })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('连接异常，暂未确认提交结果。已填写内容仍保留，请核对记录后再决定是否重试。')
  }
  let body
  try { body = await response.json() } catch { throw new Error('服务响应异常，请稍后重试。已填写内容仍保留。') }
  if (body.csrf_token) state.csrf = body.csrf_token
  if (!response.ok) {
    const message = body.error?.includes('页面已过期') ? '页面校验已更新，已填写内容保留，请再次提交。' : (body.error || body.data?.error)
    throw Object.assign(new Error(message || '操作失败，已填写内容仍保留。'), { status: response.status, loginUrl: body.login_url })
  }
  return body
}
export async function session() {
  const body = await request('/api/session')
  state.user = body.user
  state.today = body.today
  state.simulation = body.simulation || null
}
export function usePage() {
  const route = useRoute(), router = useRouter()
  const data = ref(null), error = ref(''), loading = ref(true)
  watch(() => [route.fullPath, state.revision], async (_, previous, onCleanup) => {
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    data.value = null; error.value = ''; loading.value = true
    try {
      const body = await request(route.path === '/' ? '/api/dashboard' + route.fullPath.slice(1) : '/api' + route.fullPath,
        { signal: controller.signal })
      if (body.redirect) { await router.replace(body.redirect); return }
      if (body.user !== undefined) state.user = body.user
      data.value = body.data
      state.messages = body.messages || []
    } catch (e) {
      if (e.name === 'AbortError') return
      if (e.status === 401) {state.user=null;await router.replace('/login')}
      else {if(e.status===403)await session().catch(()=>{});error.value=e.message}
    } finally { if (!controller.signal.aborted) loading.value = false }
  }, { immediate: true })
  return { data, error, loading }
}
export const meetingLabels = { published: '已发布', ended: '已结束', archived: '已归档', draft: '草稿', collecting: '待排期', cancelled: '已取消' }
export const taskLabels = { pending: '待处理', active: '进行中', review: '待验收', done: '已完成' }
export const updateLabels = { start: '开始处理', progress: '进展记录', submit: '提交结果', return: '老师退回', approve: '验收通过' }
export const overdue = task => task.status !== 'done' && task.due_date < state.today
export const stamp = value => (value || '').slice(0, 16).replace('T', ' ')
const baseRoleLabel = user => user.role==='teacher' ? ((user.mentor_type==='assistant'?'小导师':'大导师')+(user.academic_title?' · '+user.academic_title:'')) : user.is_student_mentor?'博士生小导师':({'博士':'博士生','硕士':'硕士生','本科生':'本科生'}[user.study_level]||'学生')
export const roleLabel = user => baseRoleLabel(user)+(user.account_status==='suspended'?' · 休学':'')

export const meetingTypeLabel = m => m.meeting_type==='all'?'全组大组会':m.meeting_type==='direction'||m.direction_id?(m.direction_name||'方向组会'):'跨方向组会'
export const matchesDirection = (m,id) => !id || m.meeting_type==='all' || m.direction_id===Number(id) || (m.direction_ids||[]).includes(Number(id))

export const phaseLabels={before:'会前',during:'进行中',awaiting_end:'待确认结束'}
