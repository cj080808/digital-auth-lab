import axios, { type AxiosInstance, type AxiosRequestConfig } from 'axios';
import { ElMessage } from 'element-plus';
import { useUserStore } from '../stores/user';
import router from '../router';

const instance = axios.create({
  baseURL: '',
  timeout: 10000,
  withCredentials: true,
});

// 响应拦截器
instance.interceptors.response.use(
  (response) => {
    // 二进制文件流直接返回，不做JSON格式校验
    if (response.config.responseType === 'blob') {
      return response.data;
    }
    const res = response.data;
    if (typeof res === 'string' && String(response.headers['content-type']).includes('text/html')) {
      const message = '接口返回了网页，请重新启动前端以加载最新代理配置。';
      ElMessage.error(message);
      return Promise.reject(new Error(message));
    }
    if (res.success) {
      return res.data;
    } else {
      ElMessage.error(res.error?.message || '请求失败');
      return Promise.reject(res.error);
    }
  },
  async (error) => {
    if (error.response?.data instanceof Blob) {
      try {
        error.response.data = JSON.parse(await error.response.data.text());
      } catch {
        // The server may return a plain-text error.
      }
    }
    if (error.response?.status === 401) {
      const userStore = useUserStore();
      userStore.logout();
      ElMessage.warning('登录已失效，请重新登录');
      router.replace('/login');
    } else if (error.response?.status === 404 && error.response.data?.detail === 'Not Found' && error.config?.url?.startsWith('/api/social/')) {
      ElMessage.error('当前后端未加载好友接口，请重新启动后端。');
    } else {
      ElMessage.error(error.response?.data?.error?.message || '网络连接错误');
    }
    return Promise.reject(error);
  }
);

// 类型适配：拦截器已直接返回data，覆盖Axios默认返回类型
interface RequestInstance {
  get<T = any>(url: string, config?: AxiosRequestConfig): Promise<T>;
  post<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>;
  put<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>;
  delete<T = any>(url: string, config?: AxiosRequestConfig): Promise<T>;
}

const request = instance as unknown as RequestInstance & AxiosInstance;
export default request;
