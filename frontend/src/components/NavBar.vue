<template>
  <div class="nav-bar">
    <div class="nav-left">
      <span class="logo">🔒 安全聊天系统</span>
    </div>
    <div class="nav-right">
      <el-button v-if="!enrollment" type="text" @click="$router.push('/chat')">聊天</el-button>
      <el-button type="text" @click="$router.push('/certificate')">证书管理</el-button>
      <el-button v-if="!enrollment" text @click="$router.push('/profile')">个人主页</el-button>
      <el-button v-if="enrollment || userStore.userInfo?.role === 'cert_admin'" text @click="$router.push('/recovery')">{{ enrollment ? '丢证恢复' : '证书管理台' }}</el-button>
      <span class="username">{{ userStore.userInfo?.displayName }}</span>
      <el-button size="small" @click="handleLogout">退出登录</el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { useUserStore } from '../stores/user';

import { enrollment } from '../access';
const router = useRouter();
const userStore = useUserStore();

const handleLogout = async () => {
  await userStore.logout();
  ElMessage.success('已退出登录');
  router.push('/login');
};
</script>

<style scoped>
.nav-bar {
  height: 60px;
  padding: 0 24px;
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  display: flex;
  align-items: center;
  justify-content: space-between;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.04);
}
.logo {
  font-size: 18px;
  font-weight: 600;
  color: #409eff;
}
.nav-right {
  display: flex;
  align-items: center;
  gap: 16px;
}
.username {
  color: #606266;
  font-size: 14px;
}
@media (max-width: 680px) {
  .nav-bar { height: auto; min-height: 60px; padding: 10px 12px; flex-wrap: wrap; gap: 6px; }
  .nav-right { flex-wrap: wrap; gap: 4px; }
  .nav-right .el-button { margin-left: 0; }
}
</style>
