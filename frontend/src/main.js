import { createApp, h } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import Auth from './views/Auth.vue'
import Dashboard from './views/Dashboard.vue'
import Meeting from './views/Meeting.vue'
import MeetingForm from './views/MeetingForm.vue'
import Report from './views/Report.vue'
import ReportForm from './views/ReportForm.vue'
import Task from './views/Task.vue'
import History from './views/History.vue'
import Students from './views/Students.vue'
import TeacherInvitation from './views/TeacherInvitation.vue'
import Schedule from './views/Schedule.vue'
import Affairs from './views/Affairs.vue'
import AccountPassword from './views/AccountPassword.vue'
import Advisees from './views/Advisees.vue'
import Mentors from './views/Mentors.vue'
import Research from './views/Research.vue'
import Busy from './views/Busy.vue'
import Notifications from './views/Notifications.vue'
import { session, state } from './api'
import '../../groupmeet/static/style.css'
import './style.css'

const router = createRouter({ history: createWebHistory(), routes: [
  { path: '/login', component: Auth, meta: { auth: false } },
  { path: '/register', component: Auth, meta: { auth: false } },
  { path: '/account/password', component: AccountPassword },
  { path: '/busy', component: Busy },
  { path: '/notifications', component: Notifications },
  { path: '/directions', redirect: '/' },
  { path: '/research', component: Research },
  { path: '/students/:id(\\d+)/research', component: Research },
  { path: '/advisees', component: Advisees },
  { path: '/mentors', component: Mentors },
  { path: '/mentors/:id(\\d+)', component: Advisees },
  { path: '/', component: Dashboard },
  { path: '/meetings', component: Dashboard, props: { section: 'meetings' } },
  { path: '/tasks', component: Dashboard, props: { section: 'tasks' } }, { path: '/meetings/new', component: MeetingForm },
  { path: '/meetings/collect', component: Schedule },
  { path: '/meetings/:id(\\d+)/schedule', component: Schedule },
  { path: '/meetings/:id(\\d+)/affairs', component: Affairs },
  { path: '/meetings/:id(\\d+)', component: Meeting },
  { path: '/meetings/:id(\\d+)/report', component: ReportForm },
  { path: '/reports/:id(\\d+)', component: Report }, { path: '/tasks/:id(\\d+)', component: Task },
  { path: '/history', component: History },
  { path: '/students', component: Students },
  { path: '/join-settings', component: TeacherInvitation },
  { path: '/:pathMatch(.*)*', component: { render: () => h('div', {class:'card'}, [h('h1', '页面不存在'), h('a', {href:'/'}, '返回首页')]) } },
], scrollBehavior(to, from, saved) { return saved || (to.hash ? { el: to.hash, top: 88 } : { top: 0 }) } })
let ready = false
let initializing
router.beforeEach(async to => {
  if (!ready) { await (initializing ||= session().catch(e=>{initializing=null;throw e})); ready = true }
  if (!state.user && state.simulation?.login_url && (to.path==='/login' || to.meta.auth!==false)) {
    window.location.assign(state.simulation.login_url)
    return false
  }
  if (to.meta.auth !== false && !state.user) return '/login'
  if (to.meta.auth === false && state.user) return '/'
})
createApp(App).use(router).mount('#app')
