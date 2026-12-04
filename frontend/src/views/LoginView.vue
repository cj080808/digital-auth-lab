<template>
  <div class="login-container">
    <aside class="auth-panel"><span class="brand"><span class="brand-mark" aria-hidden="true"></span>安全聊天</span>
      <div class="auth-art" aria-hidden="true"><i></i><i></i><i></i></div>
      <div class="auth-caption"><h1>登录你的账号</h1><p>{{ enrollment ? '验证账号后可领取或恢复个人证书。' : '选择个人证书，再使用同一账号登录。' }}</p></div>
    </aside>
    <el-card class="login-card">
      <h2 class="title">{{ enrollment ? '领取证书 · 验证账号' : '安全聊天登录' }}</h2>
      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-position="top"
        @submit.prevent="handleLogin"
      >
        <el-form-item label="用户名" prop="username">
          <el-input v-model="form.username" placeholder="请输入用户名" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            placeholder="请输入密码"
            show-password
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" style="width: 100%" :loading="loading" @click="handleLogin">
            登录
          </el-button>
        </el-form-item>
        <div v-if="enrollment" class="tip">
          没有账号？<el-link type="primary" @click="$router.push('/register')">去注册</el-link>
        </div>
      </el-form>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import { useRouter } from 'vue-router';
import { ElMessage, type FormInstance, type FormRules } from 'element-plus';
import { useUserStore } from '../stores/user';
import { login } from '../api/auth';

import { enrollment, homePage } from '../access';
const router = useRouter();
const userStore = useUserStore();
const formRef = ref<FormInstance>();
const loading = ref(false);

const form = ref({
  username: '',
  password: '',
});

const rules: FormRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
};

const handleLogin = async () => {
  if (!formRef.value) return;
  await formRef.value.validate(async (valid) => {
    if (!valid) return;
    loading.value = true;
    try {
      await login(form.value);
      await userStore.fetchUserInfo();
      ElMessage.success('登录成功');
      router.push(homePage);
    } catch {
      // 错误统一由拦截器提示
    } finally {
      loading.value = false;
    }
  });
};
</script>

<style scoped>
.login-container {
  width: 100%;
  height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f5f7fa;
}
.login-card {
  width: 420px;
  padding: 20px;
}
.title {
  text-align: center;
  margin-bottom: 24px;
  font-size: 22px;
  font-weight: 600;
}
.tip {
  text-align: center;
  margin-top: 10px;
}
</style>
