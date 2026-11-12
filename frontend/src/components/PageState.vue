<script setup>defineProps({ loading: Boolean, error: String })</script>
<template><p v-if="loading" class="muted" role="status">正在加载…</p><div v-else-if="error" class="notice error" role="alert">{{ error }} <router-link to="/">返回首页</router-link></div></template>
