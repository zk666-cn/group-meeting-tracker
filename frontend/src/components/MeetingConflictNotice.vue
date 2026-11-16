<script setup>
defineProps({rows:Array})
</script>
<template><section v-if="rows?.length" class="notice warning spaced"><strong>组会时间重叠</strong><p v-for="c in rows" :key="c.meeting_id+'-'+c.user_id">{{c.name}} · <router-link :to="'/meetings/'+c.meeting_id">{{c.title}}</router-link> · {{c.start_at.slice(0,16).replace('T',' ')}}—{{c.end_at.slice(11,16)}}<span v-if="c.hard">（两场均必到，请协调改期）</span><span v-else>（普通受邀冲突，请协调实际参会）</span></p></section></template>
