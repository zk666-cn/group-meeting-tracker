<script setup>
import { usePage } from '../api'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
const { data, loading, error } = usePage()
</script>
<template><PageState :loading="loading" :error="error" /><template v-if="data"><div class="page-heading"><h1>导师注册设置</h1><router-link to="/students" class="text-link">学生管理</router-link></div><section class="card narrow"><h2>{{ data.settings.group_name || '本课题组' }}</h2><p>仅为本课题组导师发放加入码，注册后可查看本组资料。学生账号由导师导入。</p><p class="hint spaced">{{ data.settings.enabled ? '导师注册已开放' : '导师注册已关闭' }}</p><label v-if="data.settings.invite_code" class="spaced">当前导师加入码<input readonly :value="data.settings.invite_code" aria-label="当前导师加入码" @focus="$event.target.select()"></label><BusinessForm action="/join-settings" class="spaced" confirm="确认更换导师加入码？原码将立即失效。"><button class="button" name="action" value="rotate">生成或更换导师加入码</button></BusinessForm><BusinessForm v-if="data.settings.invite_code" action="/join-settings" class="spaced"><button class="button secondary" name="action" :value="data.settings.enabled ? 'pause' : 'resume'">{{ data.settings.enabled ? '关闭导师注册' : '开放导师注册' }}</button></BusinessForm></section></template></template>
