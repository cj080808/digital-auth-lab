<template>
  <div class="profile">
    <NavBar />
    <main>
      <header class="identity">
        <span class="avatar">{{ me?.displayName?.slice(0, 1) }}</span>
        <div><h1>{{ me?.displayName }}</h1><span>@{{ me?.username }}</span></div>
        <el-button class="edit" @click="nickname = me?.displayName || ''; editing = true">编辑昵称</el-button>
      </header>
      <div class="columns">
        <section>
          <h2>添加好友</h2>
          <form @submit.prevent="search">
            <el-input v-model="username" clearable placeholder="输入完整用户名" aria-label="好友用户名" @input="searched = false; result = null" />
            <el-button native-type="submit" type="primary" :disabled="!username.trim()">查找</el-button>
          </form>
          <div v-if="result" class="row">
            <div><b>{{ result.displayName }}</b><small>@{{ result.username }}</small></div>
            <el-button v-if="result.state === 'none'" @click="invite">申请添加</el-button>
            <span v-else>{{ stateLabels[result.state] }}</span>
          </div>
          <p v-else-if="searched">没有找到可添加的用户。</p>
        </section>
        <section>
          <div class="heading"><h2>好友申请</h2><el-button link @click="refresh">刷新</el-button></div>
          <p v-if="loaded && !requests.length">暂无好友申请</p>
          <div v-for="peer in requests" :key="peer.id" class="row">
            <div><b>{{ peer.displayName }}</b><small>@{{ peer.username }}</small></div>
            <div v-if="peer.incoming" class="actions">
              <el-button size="small" type="primary" @click="respond(peer.id, true)">接受</el-button>
              <el-button size="small" @click="respond(peer.id, false)">拒绝</el-button>
            </div>
            <span v-else>等待对方确认</span>
          </div>
        </section>
      </div>
    </main>
    <el-dialog v-model="editing" title="编辑昵称" width="min(400px, 90vw)">
      <form @submit.prevent="save"><el-input v-model="nickname" maxlength="80" aria-label="昵称" />
        <el-button type="primary" native-type="submit" :disabled="!nickname.trim()">保存</el-button></form>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import NavBar from '../components/NavBar.vue';
import api from '../api/request';
import { useUserStore } from '../stores/user';

interface Peer { id: number; username: string; displayName: string }
type Result = Peer & { state: 'none' | 'sent' | 'incoming' | 'friend' };
const stateLabels = { sent: '已申请', incoming: '对方已申请', friend: '已是好友' };
const store = useUserStore();
const me = computed(() => store.userInfo);
const username = ref('');
const result = ref<Result | null>(null);
const searched = ref(false);
const loaded = ref(false);
const requests = ref<(Peer & { incoming: boolean })[]>([]);
const editing = ref(false);
const nickname = ref('');
async function refresh() {
  requests.value = await api.get('/api/social/requests');
  loaded.value = true;
}
async function search() {
  const query = username.value.trim();
  const found = await api.get<Result | null>('/api/social/search', { params: { username: query } });
  if (query === username.value.trim()) {
    result.value = found;
    searched.value = true;
  }
}
async function invite() {
  if (!result.value) return;
  await api.post('/api/social/request/' + result.value.id);
  await Promise.all([refresh(), search()]);
}
async function respond(id: number, accept: boolean) {
  await api.post('/api/social/respond/' + id, { accept });
  await refresh();
  if (result.value?.id === id) await search();
  window.dispatchEvent(new Event('friends-changed'));
  ElMessage.success(accept ? '已成为好友，可以进入聊天' : '已拒绝申请');
}
async function save() {
  await api.post('/api/social/profile', { nickname: nickname.value.trim() });
  await store.fetchUserInfo();
  editing.value = false;
}
onMounted(refresh);
</script>

<style scoped>
.profile { min-height: 100vh; background: #f4f7fa; color: #203749; }
main { max-width: 960px; margin: auto; padding: 32px 18px; }
.identity { display: flex; align-items: center; gap: 18px; padding: 32px; border-radius: 18px; background: #194858; color: white; }
.avatar { display: grid; place-items: center; width: 64px; height: 64px; background: #d2eee3; color: #16494c; border-radius: 20px; font-size: 32px; }
h1, h2 { margin: 0; overflow-wrap: anywhere; } h1 { font-size: 26px; } h2 { font-size: 19px; }
.edit { margin-left: auto; }
.columns { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-top: 18px; }
section { padding: 24px; border: 1px solid #dce5e9; border-radius: 15px; background: white; }
form, .heading, .row, .actions { display: flex; align-items: center; gap: 8px; }
form { margin-top: 16px; } .heading, .row { justify-content: space-between; }
.row { border-top: 1px solid #e4eaed; margin-top: 16px; padding-top: 16px; overflow-wrap: anywhere; }
small { display: block; } p, small, .row > span { color: #536875; font-size: 14px; }
@media(max-width: 680px) { .columns { grid-template-columns: 1fr; } .identity { padding: 18px; flex-wrap: wrap; } }
</style>
