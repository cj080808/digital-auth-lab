import { defineStore } from 'pinia';
import { getCurrentUser, logout as apiLogout } from '../api/auth';
import type { User } from '../types';

export const useUserStore = defineStore('user', {
  state: () => ({
    userInfo: null as User | null,
    isLogin: false,
  }),
  actions: {
    // 拉取当前登录用户信息，校验登录态
    async fetchUserInfo() {
      try {
        const res = await getCurrentUser();
        this.userInfo = res;
        this.isLogin = true;
        return true;
      } catch {
        this.isLogin = false;
        this.userInfo = null;
        return false;
      }
    },
    // 退出登录
    async logout() {
      await apiLogout();
      this.userInfo = null;
      this.isLogin = false;
    },
  },
});
