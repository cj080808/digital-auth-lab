import request from './request';
import { downloadBlob } from '../utils/download';

// 获取证书状态
export const getCertStatus = () => {
  return request.get<{ certificateStatus: string; issued: boolean }>('/api/cert/status');
};

// 下载客户端证书
export const downloadClientCert = async (password: string) => {
  const res = await request.post('/api/cert/download/client', { password }, {
    responseType: 'blob',
  });
  downloadBlob(res as unknown as Blob, 'client_certificate.p12');
};

// 下载CA根证书
export const downloadRootCert = async () => {
  const res = await request.get('/api/cert/download/root', {
    responseType: 'blob',
  });
  downloadBlob(res as unknown as Blob, 'ca_root.pem');
};
