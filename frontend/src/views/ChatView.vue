<template>
  <div class="chat-page">
    <NavBar />
    <div class="chat-container" :class="{ 'show-thread': mobileThread }">
      <!-- 左侧用户列表 -->
      <div class="user-panel">
        <div class="panel-title">
          <span>我的好友</span>
          <span class="count">{{ filteredUserList.length }} 位</span>
        </div>
        
        <!-- 搜索框 -->
        <div class="search-wrap">
          <el-input v-model="searchKey" placeholder="搜索好友" clearable size="small">
            <template #prefix>
              <el-icon><Search /></el-icon>
            </template>
          </el-input>
        </div>

        <div class="user-list">
          <div
            v-for="user in filteredUserList"
            :key="user.id"
            class="user-item"
            :class="{ active: currentUserId === user.id }"
            @click="mobileThread = true; selectUser(user)"
          >
            <div class="avatar" :style="{ background: getAvatarColor(user.id) }">
              {{ user.displayName.charAt(0) }}
            </div>
            <div class="user-info">
              <div class="name">{{ user.displayName }}</div>
              <div class="status">
                <span class="dot" :class="user.online ? 'online' : 'offline'"></span>
                {{ user.online ? '在线' : '离线' }}
              </div>
            </div>
          </div>
          <div v-if="filteredUserList.length === 0" class="no-user">{{ searchKey ? '没有匹配的好友' : '还没有好友' }}<br/><el-button link type="primary" @click="router.push('/profile')">查找好友</el-button><el-button link type="primary" @click="router.push('/plaza')">逛广场</el-button></div>
        </div>
      </div>

      <!-- 右侧聊天区 -->
      <div class="chat-panel">
        <div class="chat-header">
          <div class="header-left"><button class="back-list" @click="mobileThread = false">‹ 好友</button>
            <span v-if="currentUser" class="chat-name">{{ currentUser.displayName }}</span>
            <span v-else class="empty-tip">选择一个好友开始聊天</span>
            <span v-if="currentUser" class="chat-status">
              <span class="dot" :class="currentUser.online ? 'online' : 'offline'"></span>
              {{ currentUser.online ? '在线' : '离线' }}
            </span>
          </div>
          <div v-if="currentUser" class="header-right">
            <el-button size="small" text @click="handleClearChat">清空聊天</el-button>
          </div>
        </div>

        <div class="message-area" ref="messageRef">
          <div v-if="!currentUser" class="empty-chat">
            <div class="conversation-art" aria-hidden="true"><i></i><i></i></div>
            <h2>{{ userList.length ? '选择一位好友' : '从一句你好开始' }}</h2>
            <p>{{ userList.length ? '点选好友，打开你们的对话。' : '逛逛交友广场，或通过用户名找到认识的人。' }}</p>
            <div v-if="!userList.length" class="empty-actions"><el-button type="primary" @click="router.push('/plaza')">去交友广场</el-button><el-button @click="router.push('/profile')">查找好友</el-button></div>

          </div>

          <div v-else class="message-list">
            <template v-for="(group, dateKey) in groupedMessages" :key="dateKey">
              <div class="date-divider">
                <span>{{ dateKey }}</span>
              </div>
              <div
                v-for="msg in group"
                :key="msg.id"
                class="message-item"
                :class="isSelf(msg.senderId) ? 'self' : 'other'"
              >
                <div class="msg-avatar" :style="{ background: getAvatarColor(msg.senderId) }">
                  {{ msg.senderName?.charAt(0) || 'U' }}
                </div>
                <div class="msg-bubble">
                  <div class="msg-content">{{ xss(msg.content) }}</div>
                  <div class="msg-time">
                    {{ formatTime(msg.createdAt) }}

                  </div>
                </div>
              </div>
            </template>
          </div>
        </div>

        <!-- 表情面板 -->
        <div v-if="showEmoji" class="emoji-panel">
          <span
            v-for="emoji in emojiList"
            :key="emoji"
            class="emoji-item"
            @click="insertEmoji(emoji)"
          >
            {{ emoji }}
          </span>
        </div>

        <div class="input-area">
          <div class="input-toolbar">
            <el-button size="small" text @click="showEmoji = !showEmoji">😊 表情</el-button>
          </div>
          <el-input
            v-model="inputText"
            type="textarea"
            :rows="3"
            maxlength="2000"
            show-word-limit
            placeholder="输入消息，按 Enter 发送，Ctrl+Enter 换行"
            @keydown="handleKeydown"
            :disabled="!currentUser"
            resize="none"
          />
          <div class="send-bar">
            <span class="conn-status">
              <span class="dot online"></span>
              私聊
            </span>
            <el-button type="primary" :disabled="!inputText.trim() || !currentUser" @click="handleSend">
              发送
            </el-button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onUnmounted } from 'vue';
import { useRouter } from 'vue-router';
import { Search } from '@element-plus/icons-vue';
import { ElMessageBox, ElMessage } from 'element-plus';
import xss from 'xss';
import NavBar from '../components/NavBar.vue';
import { useUserStore } from '../stores/user';
import { getAllUsers, getPrivateMessages } from '../api/chat';
import { chatWs } from '../utils/websocket';
import type { OnlineUser, ChatMessage } from '../types';

const userStore = useUserStore();
const router = useRouter();
const mobileThread = ref(false);
const messageRef = ref<HTMLElement>();

const userList = ref<OnlineUser[]>([]);
const currentUserId = ref<number | null>(null);
const currentUser = ref<OnlineUser | null>(null);
const messageList = ref<ChatMessage[]>([]);
const inputText = ref('');
const searchKey = ref('');
const showEmoji = ref(false);
const pendingSend = new Map<string, { receiverId: number; content: string }>();

// 常用表情列表
const emojiList = ['😀', '😂', '🥰', '😎', '🤔', '😢', '😡', '👍', '👎', '❤️', '🎉', '🔥', '💯', '✅', '❌', '🙏'];

// 搜索过滤好友
const filteredUserList = computed(() => {
  if (!searchKey.value) return userList.value;
  const key = searchKey.value.toLowerCase();
  return userList.value.filter(
    u => u.displayName.toLowerCase().includes(key) || u.username.toLowerCase().includes(key)
  );
});

// 按日期分组消息
const groupedMessages = computed(() => {
  const groups: Record<string, ChatMessage[]> = {};
  messageList.value.forEach(msg => {
    const date = new Date(msg.createdAt);
    const today = new Date();
    const isToday = date.toDateString() === today.toDateString();
    const dateKey = isToday ? '今天' : formatDate(date);
    
    if (!groups[dateKey]) groups[dateKey] = [];
    groups[dateKey].push(msg);
  });
  return groups;
});

// 头像渐变色生成
const getAvatarColor = (id: number) => {
  const colors = [
    'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
    'linear-gradient(135deg, #f093fb 0%, #f5576c 100%)',
    'linear-gradient(135deg, #4facfe 0%, #00f2fe 100%)',
    'linear-gradient(135deg, #43e97b 0%, #38f9d7 100%)',
    'linear-gradient(135deg, #fa709a 0%, #fee140 100%)',
  ];
  return colors[id % colors.length];
};

// 判断是否自己发的消息
const isSelf = (senderId: number) => senderId === userStore.userInfo?.id;

// 格式化时间
const formatTime = (timeStr: string) => {
  const date = new Date(timeStr);
  return `${date.getHours().toString().padStart(2, '0')}:${date.getMinutes().toString().padStart(2, '0')}`;
};

// 格式化日期
const formatDate = (date: Date) => {
  return `${date.getMonth() + 1}月${date.getDate()}日`;
};

// 选择聊天对象
const selectUser = async (user: OnlineUser) => {
  currentUserId.value = user.id;
  currentUser.value = user;
  showEmoji.value = false;
  messageList.value = [];

  try {
    const res = await getPrivateMessages(user.id, { page: 1, pageSize: 50 });
    messageList.value = res.items;
  } catch {
    messageList.value = [];
  }

  nextTick(() => scrollToBottom());
};

// 滚动到底部
const scrollToBottom = () => {
  if (messageRef.value) {
    messageRef.value.scrollTo({
      top: messageRef.value.scrollHeight,
      behavior: 'smooth'
    });
  }
};

// 插入表情
const insertEmoji = (emoji: string) => {
  inputText.value += emoji;
  showEmoji.value = false;
};

// 键盘事件处理
const handleKeydown = (e: KeyboardEvent) => {
  if (e.key === 'Enter' && !e.ctrlKey) {
    e.preventDefault();
    handleSend();
  }
};

// 发送消息
const handleSend = () => {
  const content = inputText.value.trim();
  if (!content || !currentUserId.value || !userStore.userInfo) return;

  const requestId = chatWs.sendPrivateMessage(currentUserId.value, content);
  pendingSend.set(requestId, {
    receiverId: currentUserId.value,
    content,
  });
  inputText.value = '';
};

// 清空聊天记录
const handleClearChat = async () => {
  try {
    await ElMessageBox.confirm('确定要清空当前聊天记录吗？', '提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    });
    messageList.value = [];
  } catch {
    // 取消不做处理
  }
};

// 消息发送成功回执
const offAccepted = chatWs.on('messageAccepted', (payload, requestId) => {
  if (!requestId || !pendingSend.has(requestId) || !userStore.userInfo) return;
  const sendData = pendingSend.get(requestId)!;

  const newMsg: ChatMessage = {
    id: payload.messageId,
    senderId: userStore.userInfo.id,
    receiverId: sendData.receiverId,
    content: sendData.content,
    createdAt: payload.createdAt,
    signatureStatus: 'unverified',
  };

  messageList.value.push(newMsg);
  pendingSend.delete(requestId);
  nextTick(() => scrollToBottom());
});

// 收到对方新消息
const offReceived = chatWs.on('messageReceived', (msg: ChatMessage) => {
  if (msg.senderId === currentUserId.value) {
    messageList.value.push(msg);
    nextTick(() => scrollToBottom());
  }
});

// WS错误提示
const offError = chatWs.on('error', (payload) => {
  ElMessage.error(payload.message || '消息发送失败');
});

const offClose = chatWs.on('close', (event: CloseEvent) => {
  if (event.code === 4401) {
    userStore.$reset();
    ElMessage.warning('登录或证书已失效，请选择有效证书并重新登录。');
    router.replace('/login');
  }
});

// 页面加载
onMounted(async () => {
  chatWs.connect();
  try {
    userList.value = await getAllUsers();
    if (userList.value.length > 0) {
      await selectUser(userList.value[0]);
    }
  } catch {
    userList.value = [];
  }
});

onUnmounted(() => {
  offAccepted();
  offReceived();
  offError();
  offClose();
  chatWs.disconnect();
});
</script>

<style scoped>
.chat-page {
  width: 100%;
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, #f0f2f5 0%, #e6eaf0 100%);
}
.chat-container {
  flex: 1;
  display: flex;
  max-width: 1280px;
  width: 100%;
  margin: 20px auto;
  background: #fff;
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.08);
}

/* ========== 左侧用户面板 ========== */
.user-panel {
  width: 280px;
  border-right: 1px solid #ebeef5;
  display: flex;
  flex-direction: column;
  background: #fafbfc;
}
.panel-title {
  height: 56px;
  padding: 0 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
  font-size: 15px;
  border-bottom: 1px solid #ebeef5;
  color: #1f2329;
}
.panel-title .count {
  font-size: 12px;
  color: #909399;
  font-weight: normal;
}
.search-wrap {
  padding: 12px 16px;
  border-bottom: 1px solid #f0f2f5;
}
.user-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px 0;
}
.user-item {
  display: flex;
  align-items: center;
  padding: 10px 20px;
  cursor: pointer;
  transition: all 0.2s ease;
  margin: 0 8px;
  border-radius: 8px;
}
.user-item:hover {
  background: #f0f2f5;
}
.user-item.active {
  background: #e8f3ff;
}
.avatar {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  color: #fff;
  text-align: center;
  line-height: 42px;
  font-size: 16px;
  font-weight: 500;
  margin-right: 12px;
  flex-shrink: 0;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.1);
}
.user-info {
  flex: 1;
  min-width: 0;
}
.name {
  font-size: 14px;
  color: #1f2329;
  margin-bottom: 4px;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.status {
  font-size: 12px;
  color: #909399;
  display: flex;
  align-items: center;
  gap: 6px;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.dot.online {
  background: #52c41a;
  box-shadow: 0 0 4px rgba(82, 196, 26, 0.4);
}
.dot.offline {
  background: #c0c4cc;
}
.no-user {
  text-align: center;
  color: #c0c4cc;
  font-size: 13px;
  padding: 40px 0;
}

/* ========== 右侧聊天面板 ========== */
.chat-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.chat-header {
  height: 56px;
  padding: 0 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid #ebeef5;
  background: #fff;
}
.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}
.chat-name {
  font-weight: 600;
  font-size: 15px;
  color: #1f2329;
}
.chat-status {
  font-size: 12px;
  color: #909399;
  display: flex;
  align-items: center;
  gap: 5px;
}
.empty-tip {
  color: #909399;
  font-weight: normal;
}

.message-area {
  flex: 1;
  padding: 20px 24px;
  overflow-y: auto;
  background: #f5f7fa;
}
.empty-chat {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #909399;
}
.empty-icon {
  font-size: 48px;
  margin-bottom: 16px;
  opacity: 0.6;
}
.empty-chat p {
  margin: 4px 0;
  font-size: 14px;
}
.empty-chat .sub {
  font-size: 12px;
  color: #c0c4cc;
}

.date-divider {
  text-align: center;
  margin: 16px 0;
}
.date-divider span {
  display: inline-block;
  padding: 2px 12px;
  background: rgba(0, 0, 0, 0.06);
  color: #909399;
  font-size: 12px;
  border-radius: 10px;
}

.message-item {
  display: flex;
  margin-bottom: 18px;
  animation: fadeIn 0.2s ease;
}
@keyframes fadeIn {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}
.message-item.self {
  justify-content: flex-end;
}
.message-item.other {
  justify-content: flex-start;
}
.msg-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  color: #fff;
  text-align: center;
  line-height: 36px;
  font-size: 14px;
  flex-shrink: 0;
}
.message-item.self .msg-avatar {
  order: 2;
  margin-left: 10px;
}
.message-item.other .msg-avatar {
  margin-right: 10px;
}
.msg-bubble {
  max-width: 60%;
  padding: 10px 14px;
  border-radius: 10px;
  position: relative;
  word-break: break-word;
  line-height: 1.5;
}
.message-item.self .msg-bubble {
  background: linear-gradient(135deg, #409eff 0%, #66b1ff 100%);
  color: #fff;
  border-top-right-radius: 2px;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.25);
}
.message-item.other .msg-bubble {
  background: #fff;
  color: #1f2329;
  border-top-left-radius: 2px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
}
.msg-content {
  font-size: 14px;
}
.msg-time {
  font-size: 11px;
  opacity: 0.75;
  margin-top: 6px;
  text-align: right;
}
.msg-time .sign {
  margin-left: 4px;
}

/* ========== 表情面板 ========== */
.emoji-panel {
  border-top: 1px solid #f0f2f5;
  padding: 12px 16px;
  background: #fafbfc;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.emoji-item {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.2s;
}
.emoji-item:hover {
  background: #e8f3ff;
}

/* ========== 输入区 ========== */
.input-area {
  border-top: 1px solid #ebeef5;
  padding: 12px 20px;
  background: #fff;
}
.input-toolbar {
  margin-bottom: 8px;
}
.send-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 10px;
}
.conn-status {
  font-size: 12px;
  color: #52c41a;
  display: flex;
  align-items: center;
  gap: 6px;
}

/* ========== 滚动条美化 ========== */
.user-list::-webkit-scrollbar,
.message-area::-webkit-scrollbar {
  width: 6px;
}
.user-list::-webkit-scrollbar-thumb,
.message-area::-webkit-scrollbar-thumb {
  background: rgba(0, 0, 0, 0.15);
  border-radius: 3px;
}
.user-list::-webkit-scrollbar-track,
.message-area::-webkit-scrollbar-track {
  background: transparent;
}
</style>
