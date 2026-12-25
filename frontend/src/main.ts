import { mount } from 'svelte'
import App from './app/App.svelte'
import './styles.css'
import './desk.css'
import './evidence.css'
import './modelLab.css'
import './app/shell.css'

mount(App, { target: document.getElementById('root')! })
