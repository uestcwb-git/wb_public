/* 简单 Service Worker：仅为支持"添加到主屏幕"安装，不做离线缓存 */
self.addEventListener('install', (e) => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
