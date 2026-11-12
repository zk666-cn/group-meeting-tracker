<script setup>import { taskLabels, overdue } from '../api'; defineProps({ task: Object })</script>
<template><div class="badges"><span class="badge" :class="task.status">{{ taskLabels[task.status] }}</span><span v-if="overdue(task)" class="badge warning">已逾期</span></div></template>
