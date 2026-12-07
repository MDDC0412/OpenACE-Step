/**
 * 应用入口：装配 Pinia、Router 与全局样式。
 */

import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from './App.vue'
import router from './router'

import './styles/tokens.css'
import './styles/base.css'
import './styles/cover.css'

createApp(App).use(createPinia()).use(router).mount('#app')
