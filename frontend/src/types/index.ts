// 通用接口响应格式
export interface ApiResponse<T = any> {
  success: boolean;
  data?: T;
  error?: {
    code: string;
    message: string;
  };
}

// 用户信息
export interface User {
  id: number;
  username: string;
  displayName: string;
  role: string;
  certificateStatus: string;
}

// 在线用户
export interface OnlineUser {
  id: number;
  username: string;
  displayName: string;
  online: boolean;
}

// 单条聊天消息
export interface ChatMessage {
  id: number;
  senderId: number;
  senderName?: string;
  receiverId: number;
  content: string;
  createdAt: string;
  signatureStatus: string;
}

// 历史消息分页结果
export interface MessagePage {
  items: ChatMessage[];
  page: number;
  pageSize: number;
  total: number;
}
