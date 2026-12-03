# 分层验收

## 第一层：本地代码检查

在没有集群凭据的环境也可运行，见 [CONTRIBUTING.md](../CONTRIBUTING.md)。语法、模板和拒绝错误审批的测试只验证实现约束，不证明集群部署成功。

## 第二层：集群基础部署

默认手工方法：逐条执行[手工指南](installation.md)第 5～9 步的监听范围、rollout、PVC、`/health` 和 Route 检查。手工资源不能直接由备用 Ansible 接管。

仅当你从一开始使用 Ansible 方法时，才在同一个控制端的 `ansible/` 目录运行：

```bash
ansible-playbook verify.yml -e @"$HOME/.config/merak-ai-openshift/profile.yml"
```

备用 Ansible 自动检查下列项目；手工用户按相应 `oc` 命令核对：

- 目标 CSV 为 Succeeded。
- 控制器镜像、`WATCH_NAMESPACE` 和内存上限符合配置。
- 控制器、Backend、Scheduler、Web、Redis Deployment Available，当前 generation 已观察。
- PostgreSQL StatefulSet Ready；三个 PVC Bound。
- 在 Backend Pod 内请求 `/health` 并检查 `status=healthy`。
- 如果已有本项目 Route，检查其归属和目标，然后从控制端验证 HTTPS 200，证书校验保持启用。

补充人工核对控制器日志确实显示限定命名空间，没有另一控制器同时处理它：

```bash
# 默认命名；自定义 profile 时替换 namespace。
oc logs -n merak-ai-agent deployment/merak-operator-controller-manager --tail=50
oc get pods -n merak-ai-agent
```

`/health` 不验证外部依赖、数据库业务完整性、模型或知识库。Pod Running 也不能替代业务检查。发现重启时先调查，不因为重试成功就隐藏 OOM 等问题。

## 第三层：产品功能（逐项人工验证）

[重新手工安装验收记录](versions.md#清理后重新手工安装与业务验收2026-12-03)分别列出浏览器登录、MaaS 聊天、文本 PDF 上传和索引、DOCX 检索问答和单次定时任务的实测结果。已知异常见[故障排查](troubleshooting.md#markdown-批量导入返回-415)。

| 功能 | 操作与成功标准 | 默认基础配置是否保证 |
| --- | --- | --- |
| 登录 | 使用厂家提供的初始身份登录，完成初始口令处理，再用新口令登录 | 自身用户改密 API 已实测；UI 改密未验证，仍需逐实例验收 |
| 聊天 | 在产品支持的入口配置模型，发送短提示，得到完整回复 | 需模型权限和 Key；[MaaS 基本多轮聊天已实测](model-chat.md)，不保证所有模型协议 |
| 上传/下载 | 上传无敏感内容测试文件，读回并核对内容，随后删除 | [实验 Markdown 上传和内容读回已实测](knowledge-lab.md)；文件访问控制与浏览器直链仍未通过生产验收 |
| 知识库 | 配置所需服务，导入文件、完成 Embedding、检索命中 | [兼容链路已实测](knowledge-lab.md)：真实解析、向量、检索和 UI 问答；非原厂 MOI |
| 生成文件链接 | 用户浏览器能下载且权限符合预期，私有文件不匿名公开 | 否；上游直接链接逻辑需适配 |
| Scheduler | [单次自动触发](#单次定时任务)、仅一条执行记录、回复正确、任务自动结束 | 单次已实测，需可用的聊天模型 |
| 持久化与恢复 | [核对 PostgreSQL 实际数据目录](#重启前核对-postgresql-数据目录)，确认落在 PVC 上并备份，再按厂家支持方式测试重启和恢复 | 当前 0.3.0 现场重启持久化失败；备份恢复未验收 |

### 单次定时任务

1. 在 Merak 的「定时任务」中新建单次任务。选择已通过普通聊天验收的 AI 伙伴。指令填「只回复 `SCHEDULER-CHECK-OK`」，核对时区，并设置至少 5 分钟后的执行时间。
2. 等待计划时间。在执行记录中核对只有一条记录，来源为定时触发（`cron`），状态为成功（`success`）。打开关联会话，检查回复是 `SCHEDULER-CHECK-OK`。「立即执行」产生的记录不能用于验收自动触发。
3. 确认任务变为已结束（`ended`）且无下次执行时间。若需要日志证据，在 Bastion 用 `oc logs deployment/merak-scheduler -n merak-ai-agent --since=15m` 核对任务注册和移除记录。
4. 记录结果后删除测试任务。删除会一并清除执行历史。

### 重启前核对 PostgreSQL 数据目录

在 Bastion 执行下面的只读检查。即使 PVC 已经 Bound，也要验证正在运行的 PostgreSQL 实际写入该卷。

```bash
oc get pod merak-postgres-0 -n merak-ai-agent \
  -o jsonpath='{range .spec.containers[*].volumeMounts[*]}{.name}{" "}{.mountPath}{"\n"}{end}{range .spec.volumes[?(@.persistentVolumeClaim)]}{.name}{" "}{.persistentVolumeClaim.claimName}{"\n"}{end}'

oc exec merak-postgres-0 -n merak-ai-agent -- sh -c '
  data_dir=$(psql -XAt -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SHOW data_directory") &&
  test -n "$data_dir" &&
  printf "PostgreSQL data_directory: %s\n" "$data_dir" &&
  df -P "$data_dir"
'
```

按卷名关联 Pod 的挂载路径与 PVC，再确认 `SHOW data_directory` 所在的文件系统就是该持久卷。若对应关系无法确认，或 `df` 显示 `overlay`、挂载点为容器根目录，停止重启验收，保留现有 PVC 和知识库产物。先由产品方修正挂载并提供备份或迁移方案。修复后，在独立测试实例中先记录合成聊天和知识库的基线，再替换 Pod 核对旧会话、切片和检索结果。见[本次失败和根因](troubleshooting.md#postgresql-重启后数据丢失)。

记录实际日期、版本、集群类型、通过/失败/未测，不要记录 Key、Token、完整凭据文件或业务敏感内容。可以把去敏验收摘要作为 Issue 提交；不要公开上传 CR 全量 YAML 或 Helm release Secret。

生产验收还需要厂家的支持矩阵、备份恢复、HA、资源配额、许可证和安全审查；本项目没有完成这些工作。
