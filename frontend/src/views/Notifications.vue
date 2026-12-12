<script setup>
import {useRouter} from 'vue-router'
import {usePage,stamp} from '../api'
import PageState from '../components/PageState.vue'
import BusinessForm from '../components/BusinessForm.vue'
const {data,loading,error}=usePage(),router=useRouter()
const changePage=n=>router.push({path:'/notifications',query:{page:n}})
</script>
<template><PageState :loading="loading" :error="error"/><template v-if="data">
<div class="page-heading"><h1>通知</h1><BusinessForm v-if="data.unread" action="/notifications/read-all"><button class="button secondary">全部标为已读</button></BusinessForm></div>
<section class="card">
  <article v-for="item in data.notifications" :key="item.id" class="notification-row" :class="{unread:!item.read_at}">
    <div><h2>{{item.title}} <small v-if="!item.read_at" class="unread-label">未读</small></h2><p>{{item.body}}</p><small class="muted">{{stamp(item.created_at)}}</small></div>
    <div class="row-actions">
      <span v-if="item.agenda_acknowledged" class="badge done">已确认汇报</span>
      <BusinessForm v-if="item.agenda_ack" :action="`/meetings/${item.agenda_ack.meeting_id}/agenda/ack`"><input type="hidden" name="version" :value="item.agenda_ack.version"><button class="button small">确认汇报</button></BusinessForm>
      <BusinessForm :action="`/notifications/${item.id}/open`"><button class="button secondary small">查看</button></BusinessForm>
      <BusinessForm :action="`/notifications/${item.id}/delete`" confirm="删除这条通知？">
        <input type="hidden" name="page" :value="data.page">
        <button class="button secondary small" :aria-label="'删除通知 '+item.title">删除</button>
      </BusinessForm>
    </div>
  </article>
  <p v-if="!data.total" class="empty">暂无通知。</p><nav v-if="data.total>20" class="pagination" aria-label="通知分页"><span>共 {{data.total}} 条</span><button class="button secondary small" :disabled="data.page<=1" @click="changePage(data.page-1)">上一页</button><span>{{data.page}} / {{Math.ceil(data.total/20)}}</span><button class="button secondary small" :disabled="data.page*20>=data.total" @click="changePage(data.page+1)">下一页</button></nav>
</section>
<p class="muted notification-hint">系统运行时会检查截止日期；打开页面后显示新提醒。</p>
</template></template>
<style scoped>.notification-row{display:flex;align-items:center;justify-content:space-between;gap:18px;padding:20px 0;border-bottom:1px solid var(--line)}.notification-row:last-child{border:0}.notification-row>div{min-width:0;overflow-wrap:anywhere}.notification-row h2{font-size:16px;margin:0 0 8px}.notification-row p{margin:0 0 8px}.unread h2{color:var(--primary,#842128)}.unread-label{font-size:12px;margin-left:8px;font-weight:400}.pagination{display:flex;align-items:center;justify-content:flex-end;gap:14px;padding-top:18px;flex-wrap:wrap}.notification-hint{font-size:12px}</style>
