<script setup>
import {usePage,state} from '../api'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
const {loading,error}=usePage()
</script>
<template><PageState :loading="loading" :error="error"/><div class="page-heading"><h1>修改密码</h1></div>
<BusinessForm :key="state.revision" action="/account/password" class="card form-stack narrow">
  <label>当前密码<input type="password" name="current_password" autocomplete="current-password" required maxlength="128"></label>
  <label>新密码<input type="password" name="new_password" autocomplete="new-password" required minlength="6" maxlength="128"></label>
  <label>确认新密码<input type="password" name="confirm_password" autocomplete="new-password" required minlength="6" maxlength="128"></label>
  <p class="muted">新密码为6—128位。修改后，其他已登录窗口需要重新登录。</p>
  <div class="form-actions"><button class="button">保存新密码</button></div>
</BusinessForm></template>
