<template>
  <div class="register-container">
    <el-card class="register-card">
      <h2 class="title">用户注册</h2>
      <div v-if="issued">
        <p>账号已创建，个人证书已签发。请从下载列表打开 {{ form.username }}.p12，用刚设置的证书导入密码安装，然后进入聊天。</p>
        <a href="/ca_root.pem" download>下载 CA 根证书</a>
        <p v-if="chatUrl"><a :href="chatUrl">进入聊天登录</a></p>
      </div>
      <el-form v-else
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="110px"
        @submit.prevent="handleRegister"
      >
        <el-form-item label="用户名" prop="username">
          <el-input v-model="form.username" placeholder="3-20位字母、数字、下划线" />
        </el-form-item>
        <el-form-item label="昵称" prop="displayName">
          <el-input v-model="form.displayName" placeholder="请输入昵称" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            placeholder="至少8位，包含字母+数字"
            show-password
          />
        </el-form-item>
        <el-form-item label="证书导入密码" prop="exportPassword">
          <el-input v-model="form.exportPassword" type="password" show-password maxlength="128" autocomplete="new-password" placeholder="至少 8 个字符，安装个人证书时使用" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" style="width: 100%" :loading="loading" @click="handleRegister">
            注册并领取证书
          </el-button>
        </el-form-item>
        <div class="tip">
          已有账号？<el-link type="primary" @click="$router.push('/login')">去登录</el-link>
        </div>
      </el-form>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue';

import { ElMessage, type FormInstance, type FormRules } from 'element-plus';
import { register } from '../api/auth';

const issued = ref(false);
const chatUrl = ref('');
const formRef = ref<FormInstance>();
const loading = ref(false);

const form = ref({
  username: '',
  displayName: '',
  password: '',
  exportPassword: '',
});

const rules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { pattern: /^[a-zA-Z0-9_]{3,20}$/, message: '3-20位字母、数字、下划线', trigger: 'blur' },
  ],
  displayName: [],
  exportPassword: [{ required: true, min: 8, max: 128, message: '请输入 8 至 128 位证书导入密码', trigger: 'blur' }],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 8, message: '密码至少8位', trigger: 'blur' },
    { pattern: /^(?=.*[a-zA-Z])(?=.*\d).+$/, message: '必须包含字母和数字', trigger: 'blur' },
  ],
};

const handleRegister = async () => {
  if (!formRef.value || loading.value || issued.value) return;
  await formRef.value.validate(async (valid) => {
    if (!valid) return;
    loading.value = true;
    try {
      await register(form.value);
      issued.value = true;
      form.value.password = '';
      form.value.exportPassword = '';
      ElMessage.success('注册成功，个人证书已开始下载');
      const entry = await fetch('/chat-entry.json', { cache: 'no-store' }).then(response => response.json());
      chatUrl.value = entry.url;
    } catch {
      // 错误已在request拦截器里统一提示
    } finally {
      loading.value = false;
    }
  });
};
</script>

<style scoped>
.register-container {
  width: 100%;
  height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f5f7fa;
}
.register-card {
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
