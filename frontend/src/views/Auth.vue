<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { usePage } from '../api'
import BusinessForm from '../components/BusinessForm.vue'
import FlashMessages from '../components/FlashMessages.vue'
const route = useRoute(), register = computed(() => route.path === '/register')
const { data } = usePage()
</script>
<template>
  <div class="login-layout" :class="{'register-layout':register}"><section class="login-card" :class="{'register-card':register}">
    <img class="auth-university-logo" :src="'/static/images/gzu-logo-red.png'" alt="贵州大学" width="110" height="100">
    <h2>{{ register ? (data?.needs_setup ? '初始化课题组' : '导师注册') : '登录组会管理系统' }}</h2><p v-if="register" class="muted">{{ data?.needs_setup ? '填写课题组信息并注册大导师。' : '凭本组导师加入码注册小导师账号。学生由导师导入。' }}</p>
    <p v-if="register && data && !data.registration_open" class="notice">导师注册尚未开启。请本组导师登录后，在“学生管理 → 导师注册设置”生成加入码。</p>
    <FlashMessages/>
    <BusinessForm v-if="!register || data?.registration_open" :action="route.path" class="form-stack" data-native>
      <input v-if="register && data?.needs_setup" type="hidden" name="setup" value="yes">
      <label v-if="register && data?.needs_setup">课题组名称<input name="group_name" required maxlength="80" placeholder="请输入课题组名称"></label>
      <label v-if="register && !data?.needs_setup">导师加入码<input name="join_code" required maxlength="64" autocomplete="off" placeholder="请输入本课题组导师提供的加入码"></label>
      <label for="login-username">账号<input id="login-username" name="username" autocomplete="username" required :minlength="register ? 3 : undefined" :maxlength="register ? 32 : 80" :pattern="register ? '[A-Za-z0-9_]{3,32}' : undefined" autofocus :placeholder="register ? '3—32位英文字母、数字或下划线' : '请输入账号'"></label>
      <label v-if="register">姓名<input name="name" autocomplete="name" required maxlength="80" placeholder="请输入姓名"></label>
      <label v-if="register">职称<select name="academic_title" required><option value="" disabled selected>请选择职称</option><option>教授</option><option>副教授</option><option>讲师</option></select></label>
      <label for="login-password">密码<input id="login-password" type="password" name="password" :autocomplete="register ? 'new-password' : 'current-password'" required :minlength="register ? 8 : undefined" maxlength="128" placeholder="请输入密码"></label>
      <label v-if="register">确认密码<input type="password" name="confirm_password" autocomplete="new-password" required minlength="8" maxlength="128" placeholder="请再次输入密码"></label>
      <label v-else class="checkbox-line"><input type="checkbox" name="remember" value="yes">记住登录（30天）</label>
      <button class="button full">{{ register ? (data?.needs_setup ? '创建课题组并注册导师' : '注 册') : '登 录' }}</button>
    </BusinessForm>
    <p v-if="!register" class="muted auth-switch">忘记密码请联系导师重置。</p>
    <p class="auth-switch">{{ register ? '已有账号？' : '本课题组导师？' }} <router-link :to="register ? '/login' : '/register'">{{ register ? '返回登录' : '导师注册' }}</router-link></p>
    <img class="university-motto" :src="'/static/images/gzu-motto.png'" alt="明德至善，博学笃行" width="260" height="34">
  </section></div>
</template>
