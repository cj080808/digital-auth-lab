<template>
  <header class="sitebar">
    <RouterLink :to="homePage" class="brand"><span class="brand-mark" aria-hidden="true"></span>安全聊天</RouterLink>
    <nav class="site-tabs" aria-label="主要导航">
      <RouterLink v-for="item in tabs" :key="item.path" :to="item.path">
        <el-icon><component :is="item.icon" /></el-icon><span>{{ item.label }}</span>
        <b v-if="item.path === '/profile' && pending" :aria-label="pending+' 个好友申请'">{{ pending }}</b>
      </RouterLink>
    </nav>
    <div class="account"><span>{{ store.userInfo?.displayName }}</span><el-button text size="small" @click="logout">退出</el-button></div>
  </header>
</template>
<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { ChatDotRound, Compass, User, Key, Tickets } from '@element-plus/icons-vue';
import { useRouter } from 'vue-router';
import { useUserStore } from '../stores/user';
import { enrollment, homePage } from '../access';
import api from '../api/request';

const store = useUserStore();
const router = useRouter();
const pending = ref(0);
const tabs = computed(() => {
  const links = enrollment ? [] : [
    { path:'/chat', label:'聊天', icon:ChatDotRound },
    { path:'/plaza', label:'广场', icon:Compass },
    { path:'/profile', label:'好友与我', icon:User },
  ];
  links.push({ path:'/certificate', label:'证书', icon:Key });
  if (enrollment || store.userInfo?.role === 'cert_admin')
    links.push({ path:'/recovery', label:enrollment ? '恢复' : '管理台', icon:Tickets });
  return links;
});
async function refreshCount() {
  if (enrollment || !store.isLogin || document.hidden) return;
  try {
    const requests = await api.get<{incoming:boolean}[]>('/api/social/requests');
    pending.value = requests.filter(request => request.incoming).length;
  } catch { /* The request interceptor handles session expiration. */ }
}
let timer: number;
onMounted(() => {
  void refreshCount();
  timer = window.setInterval(refreshCount, 30000);
  window.addEventListener('friends-changed', refreshCount);
});
onUnmounted(() => { window.clearInterval(timer); window.removeEventListener('friends-changed', refreshCount); });
async function logout(){ await store.logout(); await router.replace('/login'); }
</script>
