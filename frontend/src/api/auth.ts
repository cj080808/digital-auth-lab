import request from './request';
import { downloadBlob } from '../utils/download';
import type { User } from '../types';

// 用户注册
export const register = async (data: {
  username: string;
  password: string;
  displayName?: string;
  exportPassword: string;
}) => {
  const bundle = await request.post<Blob>('/api/auth/register', data, { responseType: 'blob' });
  downloadBlob(bundle, data.username + '.p12');
};

// 用户登录
export const login = (data: { username: string; password: string }) => {
  return request.post<{ user: User }>('/api/auth/login', data);
};

// 获取当前登录用户信息
export const getCurrentUser = () => {
  return request.get<User>('/api/auth/me');
};

// 退出登录
export const logout = () => {
  return request.post('/api/auth/logout');
};
