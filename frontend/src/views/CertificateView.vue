<template>
  <div class="cert-page">
    <NavBar />
    <div class="content">
      <el-card class="cert-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span>我的数字证书</span>
            <el-tag :type="certStatus === 'valid' ? 'success' : 'warning'" size="large">
              {{ statusLabel }}
            </el-tag>
          </div>
        </template>

        <el-alert
          v-if="certStatus === 'notConfigured'"
          title="设置导入密码后，即可为当前账号签发客户端证书"
          type="info"
          :closable="false"
          class="cert-alert"
        />

        <div class="cert-info">
          <div class="info-row">
            <span class="label">证书主体</span>
            <span class="value">{{ userStore.userInfo?.username || '-' }}</span>
          </div>
          <div class="info-row">
            <span class="label">显示名称</span>
            <span class="value">{{ userStore.userInfo?.displayName || '-' }}</span>
          </div>
          <div class="info-row">
            <span class="label">签发机构</span>
            <span class="value">Simple Root CA</span>
          </div>
          <div class="info-row">
            <span class="label">证书状态</span>
            <span class="value">{{ statusLabel }}</span>
          </div>
          <div class="info-row">
            <span class="label">加密算法</span>
            <span class="value">RSA 2048 / SHA256</span>
          </div>
          <div class="info-row">
            <span class="label">证书有效期</span>
            <span class="value">1年</span>
          </div>
          <div class="info-row">
            <span class="label">证书用途</span>
            <span class="value">TLS 客户端身份认证</span>
          </div>
        </div>

        <p v-if="!canIssue && certStatus !== 'loading'">换证请携当前证书登录聊天入口，打开「证书管理」。证书已遗失、过期或挂失时，请联系管理员核验身份后补办。</p>
        <el-input v-if="canIssue" v-model="password" type="password" show-password maxlength="128" autocomplete="new-password" aria-label="证书导入密码" placeholder="设置证书导入密码（至少 8 个字符）" />
        <div class="btn-group">
          <el-button v-if="canIssue" type="primary" size="large" :disabled="password.length < 8" :loading="downloading.client" @click="handleDownloadClient">
            {{ certStatus === 'valid' ? '更换我的证书' : '签发并下载证书' }}
          </el-button>
          <el-button size="large" :loading="downloading.root" @click="handleDownloadRoot">
            下载CA根证书
          </el-button>
        </div>
        <p class="pwd-tip">请保存本次设置的密码，导入 .p12 文件时需要使用。</p>
        <section v-if="certStatus === 'valid'" class="chat-entry">
          <h3>进入聊天</h3>
          <p>在聊天设备上导入本人的 .p12 文件，并信任下载的 CA 根证书。打开下面的聊天入口，选择证书后用同一账号登录。</p>
          <template v-if="chatUrl">
            <el-button type="primary" tag="a" :href="chatUrl">进入聊天</el-button>
            <p>{{ chatUrl }}</p>
          </template>
          <p v-else>聊天地址尚未就绪。请先启动热点聊天服务，再刷新本页。</p>
        </section>
      </el-card>

      <el-card class="tip-card" shadow="never">
        <template #header>
          <span>使用说明</span>
        </template>
        <div class="tip-list">
          <div class="tip-item">
            <span class="step">1</span>
            <p>下载客户端证书后，使用本次设置的密码将 .p12 文件导入客户端</p>
          </div>
          <div class="tip-item">
            <span class="step">2</span>
            <p>CA 根证书用于验证本项目签发的客户端证书</p>
          </div>
          <div class="tip-item">
            <span class="step">3</span>
            <p>下载包包含客户端私钥，请妥善保管</p>
          </div>
          <div class="tip-item">
            <span class="step">4</span>
            <p>每次签发都会生成新的证书和私钥</p>
          </div>
        </div>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import NavBar from '../components/NavBar.vue';
import { useUserStore } from '../stores/user';
import { enrollment } from '../access';
import { downloadClientCert, downloadRootCert, getCertStatus } from '../api/cert';

const userStore = useUserStore();
const downloading = reactive({ client: false, root: false });
const password = ref('');
const certStatus = ref('loading');
const chatUrl = ref('');

const issuedHere = ref(false);
const canIssue = computed(() => !issuedHere.value && (certStatus.value === 'notConfigured' || (!enrollment && certStatus.value === 'valid')));
const labels: Record<string, string> = { loading: '查询中', valid: '证书有效', expired: '已过期', revoked: '已挂失', notConfigured: '未签发' };
const statusLabel = computed(() => labels[certStatus.value] || '状态未知');

const handleDownloadClient = async () => {
  if (certStatus.value === 'valid') {
    try {
      await ElMessageBox.confirm('换证后，使用旧证书的设备会退出聊天。请保存新证书并重新导入。', '更换我的证书', { confirmButtonText: '确认换证', cancelButtonText: '取消' });
    } catch { return; }
  }
  downloading.client = true;
  try {
    await downloadClientCert(password.value);
    password.value = '';
    certStatus.value = 'valid';
    ElMessage.success('客户端证书下载成功');
    issuedHere.value = true;

  } catch {
    // 请求拦截器已显示服务端错误。
  } finally {
    downloading.client = false;
  }
};

const handleDownloadRoot = async () => {
  downloading.root = true;
  try {
    await downloadRootCert();
    ElMessage.success('CA根证书下载成功');
  } catch {
    // 请求拦截器已显示服务端错误。
  } finally {
    downloading.root = false;
  }
};

onMounted(async () => {
  fetch('/chat-entry.json', { cache: 'no-store' })
    .then(response => response.json())
    .then(({ url }) => {
      if (typeof url === 'string' && /^https:\/\/[\d.]+:8443\/chat$/.test(url)) chatUrl.value = url;
    })
    .catch(() => { chatUrl.value = ''; });
  try {
    const res = await getCertStatus();
    certStatus.value = res.certificateStatus;
  } catch {
    certStatus.value = 'unknown';
  }
});
</script>

<style scoped>
.cert-page {
  width: 100%;
  min-height: 100vh;
  background: #f5f7fa;
}
.content {
  max-width: 1000px;
  margin: 32px auto;
  display: flex;
  gap: 24px;
}
.cert-card {
  flex: 2;
  border-radius: 12px;
}
.cert-alert {
  margin-bottom: 20px;
}
.tip-card {
  flex: 1;
  border-radius: 12px;
}
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
  font-size: 16px;
}
.cert-info {
  margin-bottom: 28px;
}
.info-row {
  display: flex;
  justify-content: space-between;
  padding: 14px 0;
  border-bottom: 1px solid #f0f2f5;
}
.info-row:last-of-type {
  border-bottom: none;
}
.label {
  color: #909399;
  font-size: 14px;
}
.value {
  color: #303133;
  font-size: 14px;
  font-weight: 500;
}
.btn-group {
  display: flex;
  gap: 12px;
}
.pwd-tip {
  margin: 12px 0 0;
  font-size: 12px;
  color: #909399;
}
.tip-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.tip-item {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}
.step {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #409eff;
  color: #fff;
  text-align: center;
  line-height: 22px;
  font-size: 12px;
  flex-shrink: 0;
  margin-top: 2px;
}
.tip-item p {
  margin: 0;
  color: #606266;
  font-size: 13px;
  line-height: 1.6;
}
</style>
