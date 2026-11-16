<script setup>
import {usePage} from '../api'
import PageState from '../components/PageState.vue'
const {data,loading,error}=usePage()
</script>
<template><PageState :loading="loading" :error="error"/><template v-if="data"><div class="page-heading"><h1>{{data.mentor?data.mentor.name+'的指导学生':'指导学生'}}</h1><router-link v-if="data.mentor" class="text-link" to="/mentors">组内导师</router-link></div><section class="card"><div class="table-wrap"><table><thead><tr><th>姓名</th><th>学号</th><th>年级</th><th>汇报历史</th></tr></thead><tbody><tr v-for="s in data.students" :key="s.id"><td>{{s.name}}</td><td>{{s.student_no||s.username}}</td><td>{{s.grade}}</td><td><router-link class="text-link" :to="'/history?student='+s.id">查看历次汇报</router-link></td></tr></tbody></table></div><p v-if="!data.students.length" class="empty">尚未关联指导学生。</p></section></template></template>
