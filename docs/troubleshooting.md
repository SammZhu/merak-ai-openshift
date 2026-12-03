# 故障排查

默认入口是[手工安装](installation.md)，[Ansible](ansible-installation.md)仅作备用。以下为默认 namespace/instance 的只读排障参考命令。自定义 profile 后替换名称；不要把含秘密的完整输出直接贴到公开 Issue。

| 现象 | 检查与处理 |
| --- | --- |
| Python/Ansible 找不到模块 | 激活项目 `.venv`，确认 `python -m pip` 和 Ansible 使用同一环境；安装 requirements.txt 和 collection requirements |
| kubeconfig 或 x509 错误 | 确认单文件 KUBECONFIG、context、身份有效期与 CA；让管理员提供正确证书链，不设置 insecure-skip-tls-verify |
| OpenShift 版本被拒绝 | 此版本只目标 4.22；先适配并验证，不直接删除断言 |
| Merak 搜不到 / Catalog 不 Ready | 检查官方目录健康与实际 PackageManifest；本项目不改全局目录，不自动回退到旧 SDK 临时目录 |
| alpha 头版本不再是 0.3.0 | 审查新 Bundle、升级图、镜像和 CRD；不要自动批准未知版本 |
| namespace/Subscription/OperatorGroup 已存在 | 不要接管外来安装。选未占用的 namespace，先和其他管理员协调；不要补标签绕过归属保护 |
| InstallPlan 没批准 | operator.yml 故意使用 Manual；审查后以 merak_approve_installplan=true 调用 install.yml |
| 计划被拒绝 | 检查其 namespace、CSV 列表和 ownerReferences。不是仅含预期 0.3.0 的本 Subscription 计划就会拒绝，不直接手工批量批准 |
| ImagePullBackOff | 确认节点 DNS/网络、仓库授权、镜像 digest。Chart 未引用 imagePullSecrets values；由管理员处理实际拉取身份 |
| PVC Pending | 看默认存储类、CSI、容量和 WaitForFirstConsumer 调度。不要给集群随意换默认类，也不要删除已有数据卷 |
| 控制器 OOMKilled | 看 lastState 和内存；本项目通过 Subscription 设 512Mi 上限，实际容量需测量，可调整外部 profile 中资源设置 |
| 后端启动时连不上数据库 | 首次 PostgreSQL 初始化时可能暂时重启；检查 PostgreSQL 日志和后端迁移结果。不要只靠增加重试掩盖永久故障 |
| 已有实例但私有状态缺失 | 停止，安全恢复原集群 UID 对应的三份私有文件。不生成新密码，不删库重建 |
| expose.yml 拒绝 | 先通过回环访问完成厂家初始账号处理，确认后设置 merak_admin_password_changed；它不是自动改密或密码验证 |
| Route 503 / TLS 失败 | 检查 Route admission、Service/EndpointSlice、Web、Ingress 域名与 CA；不要改为 HTTP 来掩盖 TLS 问题 |
| 页面能开，文件/知识库失败 | 默认没有配置这些服务；先按配置/验收文档处理。不要恢复厂家开发地址或公开 Bucket 来绕过问题 |

常用只读检查：

```bash
oc get catalogsource certified-operators -n openshift-marketplace
oc get packagemanifest merak-ai-agent -n openshift-marketplace
oc get csv,subscriptions,installplans -n merak-ai-agent
oc get deployments,statefulsets,pods,pvc,services,routes -n merak-ai-agent
oc get events -n merak-ai-agent --sort-by=.lastTimestamp
oc logs -n merak-ai-agent deployment/merak-backend --tail=100
oc logs -n merak-ai-agent merak-postgres-0 --tail=100
```

不要在公开渠道上传 `oc get merakaiagent ... -o yaml`、Secret、kubeconfig、私有状态或未经审阅的应用日志。上游 CR status 可能含渲染后的 Secret。

失败会停止流程，不自动删除 Namespace、CR、PVC 或集群级对象。不提供强制卸载、finalizer 删除、重置数据库或跨版本升级入口。清理前先备份，并由管理员按厂家的资源回收语义处理。


## Markdown 批量导入返回 415

2026-12-03 的重新安装验收中，一次 Markdown 批量导入中，MOI API 兼容服务返回 HTTP 415，Merak 批量导入接口向调用端返回 HTTP 500。兼容服务这一分支按实际收到的文件名后缀判断，接受 `.md`、`.txt`、`.pdf`、`.docx`。当次未记录收到的实际文件名，因此无法确认这次 415 的直接原因。

后续在 Bastion 用 `curl` 向同一批量接口显式提交两份仓库样例 Markdown，Merak 返回 201，MOI 返回 200，两份文件均完成向量化。这次未复现 415，原请求在 MOI 侧的实际文件名仍未知。失败可能发生在原文件和记录已保存之后，重试前先查看文档列表。

## Swagger 批量导入没有文件选择器

本次实例的 OpenAPI 3.1 将 `POST /api/v1/files/import-files` 的 `files` 声明为数组，元素以 `contentMediaType: application/octet-stream` 标记。实际 Swagger UI 显示 `array<string>`、文本框和 **Add string item**，没有文件选择器。填写文件名或粘贴正文不能代替 multipart 文件项。单文件 `import-file` 返回 201 也只代表保存原文，不会触发向量化。

批量上传请用[已验证的 Bastion 命令](knowledge-lab.md#bastion-批量上传)。Swagger 表单问题单独记录，暂无证据表明它导致了原来的 415。

## 知识库会话一直显示等待

在同一轮验收中，一次知识库提问已进入模型调用，约 2.5 秒后 Agent 结束。会话记录只保留用户问题，未保存助手回复、工具调用或错误；查询 Embedding 服务没有收到请求。页面仍显示等待，刷新后也没有补出回复。同模型的普通聊天能回复；从同一 Backend 发往同一 MaaS 的最小流式工具请求也正常返回工具调用并结束。

随后进行了[三轮复测](versions.md#知识库问答复测)，均快速返回，本轮未复现一直等待。第一次原问题只确认了正确回复；显式要求检索和再次发送原问题这两轮均在日志中确认了检索。

原异常原因仍未确认。现有证据无法区分该次模型响应为空，还是 Merak 在处理响应时丢失了事件。复查时记录发送时间，关联 Backend、查询 Embedding 日志和会话事件；仅凭 HTTP 200 或页面仍在等待，无法判断 Agent 是否仍在执行。


## PostgreSQL 重启后数据丢失

2026-12-03，在 Merak Operator 0.3.0 的手工实例中依次重建 PostgreSQL、MatrixOne 和 Backend Pod。6 个 PVC 的 UID、PV 绑定和 Bound 状态均保持一致。Backend 健康接口恢复为 healthy，但原聊天记录和知识库列表不再可见，产品管理员回到初始化状态。

PostgreSQL 新 Pod 的日志出现 `initdb`，随后 Backend 在空库执行迁移并重新创建初始管理员。Chart 把 PostgreSQL PVC 挂在 `/var/lib/postgresql`，现场使用的 Red Hat PostgreSQL 18 镜像实际使用 `/var/lib/pgsql/data/userdata`。`SHOW data_directory` 与 `df` 确认实际目录在容器的 `overlay` 可写层，PVC 挂载目录未发现 `PG_VERSION`。因此 Pod 被替换时，新容器没有接续旧数据库。

旧 DOCX 的 MOI 任务和产物仍在专用卷上，不能据此判断 PostgreSQL 会话及知识库元数据可恢复。本轮没有完成旧数据库恢复。保留现有 PVC 和 MOI 产物。若管理员被重新初始化，先限制应用入口访问，再按组织流程处置账号。产品方应将 PVC 挂载配置与所用镜像的实际数据目录对齐，再用合成数据按[重启前检查](acceptance.md#重启前核对-postgresql-数据目录)和重启后复核进行验收。

后续在本次测试命名空间通过派生镜像把实际数据目录切换到已挂载的卷。迁移和再次替换 Pod 后复核通过。该结果记录为现场补救，原厂配置的失败结论保留，厂商正式修复尚待回归验收。见[最终验收结论](versions.md#手工安装最终验收结论)。
