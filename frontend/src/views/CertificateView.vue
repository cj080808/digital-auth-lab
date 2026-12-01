<template>
  <div class="cert-page">
    <NavBar />
    <div class="content">
      <el-card class="cert-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span>我的数字证书</span>
            <el-tag :type="certStatus === 'valid' ? 'success' : 'warning'" size="large">
              {{ certStatus === 'valid' ? '证书有效' : '未签发' }}
            </el-tag>
          </div>
        </template>

        <el-alert
          v-if="!certIssued"
          title="点击下载按钮将自动为您签发客户端证书"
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
            <span class="value">{{ userStore.userInfo?.certificateStatus || '-' }}</span>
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
            <span class="value">客户端身份认证 + 加密通信</span>
          </div>
        </div>

        <div class="btn-group">
          <el-button type="primary" size="large" :loading="downloading.client" @click="handleDownloadClient">
            下载客户端证书
          </el-button>
          <el-button size="large" :loading="downloading.root" @click="handleDownloadRoot">
            下载CA根证书
          </el-button>
        </div>
        <p class="pwd-tip">客户端证书默认导入密码：123456</p>
      </el-card>

      <el-card class="tip-card" shadow="never">
        <template #header>
          <span>使用说明</span>
        </template>
        <div class="tip-list">
          <div class="tip-item">
            <span class="step">1</span>
            <p>下载客户端证书后，双击导入浏览器，输入密码即可完成双向身份认证</p>
          </div>
          <div class="tip-item">
            <span class="step">2</span>
            <p>导入CA根证书可建立完整信任链，消除浏览器安全警告</p>
          </div>
          <div class="tip-item">
            <span class="step">3</span>
            <p>证书私钥由本地加密存储，请勿泄露给他人</p>
          </div>
          <div class="tip-item">
            <span class="step">4</span>
            <p>证书过期前请重新下载签发，避免影响正常使用</p>
          </div>
        </div>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import NavBar from '../components/NavBar.vue';
import { useUserStore } from '../stores/user';
import { downloadClientCert, downloadRootCert, getCertStatus } from '../api/cert';

const userStore = useUserStore();
const downloading = reactive({ client: false, root: false });
const certIssued = ref(false);

const certStatus = computed(() => userStore.userInfo?.certificateStatus || 'notConfigured');

const handleDownloadClient = async () => {
  downloading.client = true;
  try {
    await downloadClientCert();
    ElMessage.success('客户端证书下载成功');
    await userStore.fetchUserInfo();
    certIssued.value = true;
  } catch {
    ElMessage.error('证书下载失败，请稍后重试');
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
    ElMessage.error('证书下载失败，请稍后重试');
  } finally {
    downloading.root = false;
  }
};

onMounted(async () => {
  try {
    const res = await getCertStatus();
    certIssued.value = res.issued;
  } catch {
    certIssued.value = false;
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
