export const enrollment = window.location.protocol === 'http:' || window.location.port === '8444';
export const homePage = enrollment ? '/certificate' : '/chat';
