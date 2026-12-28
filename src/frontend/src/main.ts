import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import './style.css'
import './observatory.css'
import './workbench-context.css'
import './overview-layout.css'
createApp(App).use(createPinia()).mount('#app')
