<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { usePage } from '../api'
import BusinessForm from '../components/BusinessForm.vue'
const route = useRoute(), register = computed(() => route.path === '/register')
usePage()
</script>
<template>
  <div class="login-layout" :class="{'register-layout':register}"><section class="login-card" :class="{'register-card':register}">
    <img class="auth-university-logo" :src="'/static/images/gzu-logo-red.png'" alt="贵州大学" width="110" height="100">
    <h2>{{ register ? '学生注册' : '登录组会管理系统' }}</h2><p v-if="register" class="muted">新账号为普通学生。</p>
    <BusinessForm :action="route.path" class="form-stack" data-native>
      <label for="login-username">账号<input id="login-username" name="username" autocomplete="username" required :minlength="register ? 3 : undefined" :maxlength="register ? 32 : 80" :pattern="register ? '[A-Za-z0-9_]{3,32}' : undefined" autofocus :placeholder="register ? '3—32位英文字母、数字或下划线' : '请输入账号'"></label>
      <label v-if="register">姓名<input name="name" autocomplete="name" required maxlength="80" placeholder="请输入姓名"></label>
      <label for="login-password">密码<input id="login-password" type="password" name="password" :autocomplete="register ? 'new-password' : 'current-password'" required :minlength="register ? 8 : undefined" maxlength="128" placeholder="请输入密码"></label>
      <label v-if="register">确认密码<input type="password" name="confirm_password" autocomplete="new-password" required minlength="8" maxlength="128" placeholder="请再次输入密码"></label>
      <label v-else class="checkbox-line"><input type="checkbox" name="remember" value="yes">记住登录（30天）</label>
      <button class="button full">{{ register ? '注 册' : '登 录' }}</button>
    </BusinessForm>
    <p class="auth-switch">{{ register ? '已有账号？' : '还没有账号？' }} <router-link :to="register ? '/login' : '/register'">{{ register ? '返回登录' : '学生注册' }}</router-link></p>
    <img class="university-motto" :src="'/static/images/gzu-motto.png'" alt="明德至善，博学笃行" width="260" height="34">
  </section></div>
</template>
