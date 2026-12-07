export interface OpsRunbook {
  id: string;
  title: string;
  text: string;
}

// Adapted selectively from the saved prototype. All time windows refer to this SSH session.
export const runbooks: OpsRunbook[] = [
  {
    id: 'cpu-spike', title: 'CPU 峰值',
    text: '先核对会话曲线实际覆盖的时间、CPU 是否回落及是否反复升高。当前高占用时查看进程排行；ps 的 %CPU 是进程存活期间的平均值，不是采样瞬时值。只有整机峰值而没有当时进程样本，无法定位当时进程。结合相同时间的服务日志复查，勿把单次峰值直接归因为某进程。'
  },
  {
    id: 'disk-growth', title: '磁盘增长',
    text: '按挂载点分别核对总量、已用及可用空间。当前快照只能说明此刻容量；没有同一挂载点的历史样本，不能断言增长速率。需要进一步定位时，在终端以当前账号权限查看对应文件系统内的日志、缓存和业务目录；不要直接清理文件。'
  },
  {
    id: 'collection-interrupted', title: '采集中断',
    text: '先看最后采样时间、连接是否仍有效，以及终端或文件传输是否占用 SSH 工作线程。监控页不可见时停止自动采样；断线停止采样，重连后开启新会话。缺口表示没有观测，不能解释成主机空闲、CPU 为零或网络无流量。'
  }
];

export function matchingRunbooks(question: string): OpsRunbook[] {
  const selected: OpsRunbook[] = [];
  if (/CPU|cpu|卡|慢|性能|负载|峰值|进程/.test(question)) selected.push(runbooks[0]);
  if (/磁盘|空间|增长|挂载|disk/i.test(question)) selected.push(runbooks[1]);
  if (/中断|缺口|采集|断线|没有数据|监控/.test(question)) selected.push(runbooks[2]);
  return selected.length > 0 ? selected : runbooks;
}
