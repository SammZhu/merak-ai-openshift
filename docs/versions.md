# 版本与验证记录

## 当前入口与工作流

2026-12-02 建立本仓库。用户随后明确指定手工步骤为默认入口，Ansible 保留为备用；相应文档和手工 YAML 已同步。目标 OpenShift 4.22、Merak Operator 0.3.0，在线、amd64、全新独立 namespace。**当前 Ansible 实现尚未在真实集群完成安装/重跑/恢复验收。** 实际完成的本地测试见 CI 和维护说明；不能把历史手工记录改写为新入口已验证。

## 为什么从 OperatorHub 安装

历史 0.1.0 声明的目录范围为 `v4.8-v4.14`，在原 4.22 实验集群没有 PackageManifest，因此当时通过 `operator-sdk run bundle` 创建临时 Catalog 安装。该测试方式不是本仓库主入口。

0.3.0 的公开 annotations 修正为 `v4.22`；发布记录列出已更新 4.22 等认证索引，因此本项目使用官方目录的 Subscription，但仍在用户集群检查实际可见性。

- [0.3.0 CSV](https://github.com/redhat-openshift-ecosystem/certified-operators/blob/main/operators/merak-ai-agent/0.3.0/manifests/merak-ai-agent.clusterserviceversion.yaml)
- [0.3.0 Bundle annotations](https://github.com/redhat-openshift-ecosystem/certified-operators/blob/main/operators/merak-ai-agent/0.3.0/metadata/annotations.yaml)
- [PR #9928 发布摘要](https://github.com/redhat-openshift-ecosystem/certified-operators/pull/9928#issuecomment-6439287068)

## 0.1.0 与 0.3.0

检查时，两版各 8 个 Bundle 文件，6 个完全相同，主要差异是 CSV 版本、OpenShift 范围和 `olm.skipRange`。控制器镜像 digest 相同，因而内置 Chart 仍相同；关联业务镜像 digest 也未改变。不能把 Bundle 升版等同于产品功能已升级。

0.3.0 中 `olm.skipRange: '>=1.0.0 <0.3.0'` 是空区间，且 CSV 未增加 replaces。实际 FBC channel graph 可能另行定义路径，因此不能只凭 CSV 断言可以或不能升级。本项目**不执行旧环境升级或临时 Catalog 迁移**。

## 历史现场证据的边界

此前在 OpenShift 4.22.17 手工安装 0.1.0：五类业务组件运行、三个 PVC Bound、外部 HTTPS Route 可访问。控制器原 128Mi 限制发生过 OOM，后来限制监听 namespace。业务功能未完成整体验收。

NooBaa 另有独立 S3 接口测试证据：上传下载、分段上传、预签名 HTTPS 成功；没有接入 Merak 完成端到端验证。这个实验不能被当成本仓库已支持 NooBaa/知识库的证据。

公开资料只引用产品版本和去敏结论，不分发历史环境地址、真实配置、账号口令、API Key、原始业务日志、厂家内置开发凭据或提取出的应用源码。

## 上游机制参考

- [OpenShift Operator 安装及 Subscription 配置](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/operators/administrator-tasks)
- [OLM 升级图与 skipRange](https://olm.operatorframework.io/docs/concepts/olm-architecture/operator-catalog/creating-an-update-graph/)
- [Ansible kubernetes.core.k8s](https://docs.ansible.com/projects/ansible/latest/collections/kubernetes/core/k8s_module.html)
- [Ansible kubernetes.core.k8s_info](https://docs.ansible.com/projects/ansible/latest/collections/kubernetes/core/k8s_info_module.html)

## 本次 0.3.0 手工现场验证（2026-12-03）

通过 Bastion，在 OpenShift 4.22.22 / amd64 按默认手工指南完成一次全新安装。五节点 Ready、默认 Ceph RBD、官方 certified-operators 的 alpha 通道提供 0.3.0。Ansible 仍只有离线验证，不能据此声称真实 Ansible 安装、重跑或恢复通过。

| 检查 | 实际结果 |
| --- | --- |
| 已有安装 | 获授权后仅通过原 Subscription 注入 WATCH_NAMESPACE；新 Pod 日志确认仅监听自身 namespace，原安装保留 |
| 变更边界 | 原 Subscription/Deployment 除该变量外的 spec 一致；原 Service/Route/StatefulSet/PVC spec 和 UID 一致；共享 CRD spec/UID、原共享 ClusterRole rules/UID 一致 |
| OLM | 手工示例创建独立 namespace、OperatorGroup、Manual Subscription；审阅准确计划后批准，CSV Succeeded |
| 新控制器 | 日志仅监听新 namespace，512Mi 内存限制生效 |
| 配置与镜像 | oc process --local 一次生成仓库外私有 YAML，client dry-run 后创建 CR；固定 digest 镜像拉取成功 |
| 组件与存储 | Backend、Scheduler、Web、Redis、PostgreSQL 就绪；三个 PVC Bound，共申请 35Gi；检查时无 Pod 重启 |
| 健康 | rollout 早于 HTTP 启动；等待数据库迁移及 Application startup complete 后，/health 返回 healthy |
| 产品账号 | 仅修改新实例自身用户；PATCH 200，新密码登录 200，初始密码 401；私有凭据文件 600 |
| Route | 额外创建 edge Route，Admitted=True；校验证书的 HTTPS 200，HTTP 302 跳转 HTTPS，经 HTTPS 登录 API 200 |
| 浏览器 | HTTPS 进入登录页，可见邮箱、密码和继续按钮；未验证完整 UI 业务流程 |

根据现场结果补充已有控制器处理、HTTP 就绪等待及改密 API 步骤；备用 Ansible 的健康请求增加重试，离线模拟覆盖首次拒绝连接后成功。

后续同日通过产品 UI 配置一个私有 OpenAI 兼容 MaaS 模型，模型 ID 为 `llama-scout-17b`，Merak 模型名称使用 `openai/llama-scout-17b`。连接测试成功；创建 AI 伙伴后中文算术回答、多轮上下文、刷新后会话读取通过。完整步骤见[模型与聊天](model-chat.md)，不公开实际 endpoint 或 Key。

**未测或未配置：**Embedding、对象存储、MatrixOne/MOI、知识库、文件上传下载、Scheduler 业务任务、重启持久化、备份恢复、升级、HA 和容量。基础通过不等于功能或生产验收完成。

公开记录仅含去敏结论，不包含现场域名、SSH 入口、真实口令、私有 YAML 或原始日志；原始备份和私有验证证据保留在仓库之外。
