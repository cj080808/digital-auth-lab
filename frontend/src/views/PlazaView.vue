<template>
  <NavBar />
  <main class="plaza">
    <header><h1>交友广场</h1><el-button :disabled="busy" @click="load()">刷新</el-button></header>
    <form @submit.prevent="publish">
      <label for="intro">分享你感兴趣的话题</label>
      <el-input id="intro" v-model="draft" type="textarea" :rows="3" maxlength="500" show-word-limit placeholder="最近在学什么？想找谁一起交流？" />
      <footer><small>所有已登录的聊天用户可见</small><el-button native-type="submit" type="primary" :disabled="busy || !draft.trim()">发布帖子</el-button></footer>
    </form>
    <p v-if="ready && !items.length">广场还没有帖子，来发第一条自我介绍吧。</p>
    <article v-for="post in items" :key="post.id">
      <header><div><strong>{{ post.author.displayName }}</strong><small>@{{ post.author.username }} · {{ new Date(post.createdAt).toLocaleString() }}</small></div>
        <el-button v-if="post.state === 'none'" :disabled="busy" @click="invite(post)">加好友</el-button>
        <el-button v-else-if="post.state === 'incoming'" @click="$router.push('/profile')">处理好友申请</el-button>
        <small v-else>{{ labels[post.state] }}</small>
      </header>
      <p>{{ post.content }}</p>
    </article>
    <el-button v-if="more" :disabled="busy" @click="load(true)">加载更多</el-button>
  </main>
</template>
<script setup lang="ts">
import { onMounted, ref } from 'vue';
import NavBar from '../components/NavBar.vue';
import api from '../api/request';
import type { User } from '../types';
type State = 'self' | 'friend' | 'sent' | 'incoming' | 'none';
interface Post { id: number; content: string; author: Pick<User,'id'|'username'|'displayName'>; createdAt: string; state: State }
const labels = { self: '我的帖子', friend: '已是好友', sent: '已申请' };
const items = ref<Post[]>([]), draft = ref(''), busy = ref(false), more = ref(false), ready = ref(false);
async function fetchPage(append: boolean) {
  const before = append ? items.value.at(-1)?.id : 0;
  const page = await api.get<{items: Post[]; more: boolean}>('/api/social/posts', { params: {before} });
  items.value = append ? [...items.value, ...page.items] : page.items;
  more.value = page.more;
  ready.value = true;
}
async function load(append = false) {
  busy.value = true;
  try { await fetchPage(append); } finally { busy.value = false; }
}
async function publish() {
  if (busy.value || !draft.value.trim()) return;
  busy.value = true;
  try {
    await api.post('/api/social/posts', { content: draft.value.trim() });
    draft.value = '';
    await fetchPage(false);
  } finally { busy.value = false; }
}
async function invite(post: Post) {
  busy.value = true;
  try {
    await api.post('/api/social/request/' + post.author.id);
    const peer = await api.get<{state:State}>('/api/social/search',{params:{username:post.author.username}});
    for (const item of items.value) if (item.author.id === post.author.id) item.state = peer.state;
  } finally { busy.value = false; }
}
onMounted(() => load());
</script>
<style scoped>
.plaza{max-width:760px;margin:32px auto;padding:0 18px;color:#203749}
header,footer{display:flex;align-items:center;justify-content:space-between;gap:12px}
h1{font-size:28px} form,article{padding:22px;border-radius:14px;margin-bottom:16px}
form{background:#edf5f4} label{display:block;font-weight:650;margin-bottom:12px} footer{margin-top:12px}
article{background:white;border:1px solid #dbe5e8} small{display:block;color:#526978;font-size:13px}
article p{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.6} strong{overflow-wrap:anywhere}
</style>
