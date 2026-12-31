<script lang="ts">
  import { resource } from '$lib/resource.svelte'
  const query = resource<{ version: string; revision: string }>(() => '/api/v1/version')
  const info = $derived(query.data ?? { version: '—', revision: query.error })
  const repo = 'https://github.com/Heaven-bo/a-share-signal-lab'
</script>

<section class="panel lab">
  <p class="eyebrow">RELEASES / NAS</p>
  <h2>版本管理</h2>
  <p>后端版本 {info.version} · 构建提交 {info.revision.slice(0, 12)}</p>
  <p>
    <a href={repo + '/releases'}>正式版本与固定配置</a> · <a href={repo + '/actions'}>构建状态与离线包</a>
    · <a href={repo + '/blob/main/CHANGELOG.md'}>更新记录</a>
  </p>
  <p><a href="#history">数据管理 · 历史补齐、短期回填与同步行业 →</a></p>
  <h3>绿联 Docker 更新与回滚</h3>
  <p>
    先停止项目并备份数据目录。选择目标版本，同时更换 api 和 web
    的镜像标签，保留原端口、环境变量和数据挂载，再重新部署。
  </p>
  <p>latest 跟随正式版。旧版如果不兼容新版数据库，需恢复相应备份。</p>
</section>
