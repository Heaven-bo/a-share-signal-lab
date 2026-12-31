export const routes = {
  overview: '市场总览',
  watch: '我的自选',
  history: '数据管理',
  research: '异动研究',
  heat: '板块热力',
  screen: '条件选股',
  chart: '个股日 K',
  opening: '开盘竞价',
  ladder: '涨停梯队',
  cycle: '情绪与龙头',
  lab: '模型研究',
  analysis: '深度分析',
  test: '策略回测',
  paper: '模拟账户',
  quality: '数据质量',
  system: '版本管理',
}
export function route(hash: string) {
  const name = hash.slice(1)
  return /^(?:(?:chart|research|test)\/[0-9]{6}|study\/(?:low|early|down))$/.test(name) ||
    Object.hasOwn(routes, name)
    ? name
    : 'overview'
}
