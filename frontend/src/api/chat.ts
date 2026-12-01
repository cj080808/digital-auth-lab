import request from './request';
import type { OnlineUser, MessagePage } from '../types';

// 获取所有注册用户（含在线/离线状态）
export const getAllUsers = () => {
  return request.get<OnlineUser[]>('/api/users');
};

// 仅获取在线用户（兼容保留）
export const getOnlineUsers = () => {
  return request.get<OnlineUser[]>('/api/users/online');
};

// 获取私聊历史消息
export const getPrivateMessages = (
  userId: number,
  params: { page: number; pageSize: number }
) => {
  return request.get<MessagePage>(`/api/messages/private/${userId}`, { params });
};
