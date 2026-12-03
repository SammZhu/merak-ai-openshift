# 版本与验证记录

## 当前入口与工作流

2026-12-02 建立本仓库。用户随后明确指定手工步骤为默认入口，Ansible 保留为备用；相应文档和手工 YAML 已同步。目标 OpenShift 4.22、Merak Operator 0.3.0，在线、amd64、全新独立 namespace。**备用基础安装 Ansible 尚未在真实集群完成安装/重跑/恢复验收；可选知识库扩展的实测单独记录。** 实际完成的本地测试见 CI 和维护说明；不能把历史手工记录改写为新入口已验证。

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

NooBaa 另有独立 S3 接口测试证据：上传下载、分段上传、预签名 HTTPS 成功；那个历史实验没有接入 Merak，不能将其当作知识库证据。本次新的集成验证见后文 2026-12-03 记录。

公开资料只引用产品版本和去敏结论，不分发历史环境地址、真实配置、账号口令、API Key、原始业务日志、厂家内置开发凭据或提取出的应用源码。

## 上游机制参考

- [OpenShift Operator 安装及 Subscription 配置](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/operators/administrator-tasks)
- [OLM 升级图与 skipRange](https://olm.operatorframework.io/docs/concepts/olm-architecture/operator-catalog/creating-an-update-graph/)
- [Ansible kubernetes.core.k8s](https://docs.ansible.com/projects/ansible/latest/collections/kubernetes/core/k8s_module.html)
- [Ansible kubernetes.core.k8s_info](https://docs.ansible.com/projects/ansible/latest/collections/kubernetes/core/k8s_info_module.html)

## 首次 0.3.0 手工现场验证（2026-12-03）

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

同日继续完成[知识库实验](knowledge-lab.md)：已有 NooBaa 私有桶、Ollama/nomic-embed-text CPU Embedding、官方 MatrixOne 4.2.8 热修复镜像，以及自建 MOI API 兼容服务。两个 Markdown 导入后状态 completed；数据库两条 768 维向量，真实 Top-1 查询命中目标文档。UI 中新建并绑定知识库的伙伴实际调用 load_knowledgebase，返回文档中的唯一事实及文件名；缺失事实明确回答未提供。

依赖安装与配置两个 Ansible 入口现场重跑均为 changed=0，后端 Pod UID 和依赖凭据不变；原安装既有 Service/Route/StatefulSet/PVC 的 spec/UID 保持不变。

额外处理：RWO 卷滚动更新等待、MatrixOne 角色授权、原 Chart 未渲染知识库任务模块需要的 REDIS_PASSWORD。保留原 Redis 认证，不公开桶。应用下载路径及访问控制仍存在限制，私有记录保留具体证据。

**仍未验收：**原厂 MOI、RAGFlow、OCR、生成文件直链、文件生产访问控制、Scheduler 业务任务、重启数据恢复、备份恢复、升级、HA 和容量。

公开记录仅含去敏结论，不包含现场域名、SSH 入口、真实口令、私有 YAML 或原始日志；原始备份和私有验证证据保留在仓库之外。


## 清理后重新手工安装与业务验收（2026-12-03）

在 OpenShift 4.22.22 / amd64 上清理旧 Merak 项目后，从 Bastion 按手工指南重新安装 Operator 0.3.0。安装人员执行文档步骤，验收人员复核输出和只读日志。备用基础安装 Ansible 不在本轮范围内；知识库依赖通过可选扩展的两个 Ansible Playbook 部署并接入。

| 验收项 | 实际结果 |
| --- | --- |
| Operator | certified-operators 的 alpha 通道提供 0.3.0；人工批准对应 InstallPlan，CSV Succeeded，控制器 rollout 完成；日志确认只监听安装 namespace |
| 实例与健康 | 五个应用组件就绪，三个基础 PVC Bound，Backend /health 返回 healthy。Backend 首次启动有 3 次重启，最近一次失败日志显示 PostgreSQL 拒绝连接；随后恢复 |
| 登录与入口 | 自身用户改密返回 200，新口令登录返回 200，初始口令返回 401；HTTPS Route 指向 Web、edge/Redirect、Admitted=True，HTTPS 返回 200，浏览器用新口令登录成功 |
| 聊天 | 私有 MaaS 模型连接测试通过，首轮算术答对；同一会话追问正确回忆测试代号，刷新后两轮消息可见 |
| 知识库依赖 | 私有 NooBaa 桶与三个新增 PVC Bound；MatrixOne、Ollama 和 MOI API 兼容服务就绪，本地 Embedding 模型加载成功 |
| Markdown 批量上传 | Bastion 使用 `curl` 显式提交两份样例 Markdown，Merak 返回 201，MOI 返回 200，两份状态均为 completed。Swagger 批量表单实际显示文本框，未提供文件选择器 |
| PDF 上传及索引 | 从 Merak 页面导入一份文本 PDF，HTTP 201，状态 completed，生成 16 个切片；本轮未验证该 PDF 的检索问答 |
| DOCX 检索问答 | DOCX 上传 HTTP 201，状态 completed，生成 3 个切片。显式要求检索后，Agent 调用 `load_knowledgebase`，查询 Embedding 返回 200，检索返回 3 条结果；回复给出 `kubeVersion` 并引用上传的 DOCX |
| 单次定时任务 | 到点自动触发，只有 1 条执行记录，来源为 `cron`，状态为 `success`，约 3.6 秒。关联会话回复 `SCHEDULER-CHECK-OK`。任务自动转为 `ended`，无下次执行时间，Scheduler 日志确认已从调度队列移除 |
| Pod 重建后数据持久化 | 未通过。PostgreSQL、MatrixOne 和 Backend Pod 已换新，6 个 PVC 仍关联原 PV；Backend healthy，但原聊天和知识库列表不可见，管理员重新初始化。已确认 PostgreSQL 数据目录在容器可写层，未落在 PVC 上。旧 DOCX 的 MOI 产物仍在，数据库未恢复。见[根因和重启前检查](troubleshooting.md#postgresql-重启后数据丢失) |

本轮的 [Markdown 导入 415](troubleshooting.md#markdown-批量导入返回-415) 和 [会话一直显示等待](troubleshooting.md#知识库会话一直显示等待) 分别记录。[Swagger 批量表单限制](troubleshooting.md#swagger-批量导入没有文件选择器)单独记录，原 415 原因仍未确认。会话等待异常在下方复测中未复现，原因仍未确认。文件下载和生产访问控制不属于本轮通过项。定时任务验收覆盖单次自动执行，周期任务与故障恢复未验证。


### 知识库问答复测

使用同一已绑定知识库的 AI 伙伴、同一 MaaS 模型和已索引的 DOCX。三轮都保存了包含 `kubeVersion` 和 DOCX 来源的回复。用 Backend、查询 Embedding 日志与会话记录交叉核对，以工具调用作为检索通过的证据。

| 轮次 | 结果 | 是否确认检索 |
| --- | --- | --- |
| 原问题 | 约 2 秒返回，答案和来源正确 | 未在该轮日志观察到 `load_knowledgebase` 或查询 Embedding，不能据回复判定检索通过 |
| 显式要求先检索并注明来源 | 约 4 秒返回，答案和来源正确 | 确认 `load_knowledgebase` 执行，查询 Embedding 返回 HTTP 200，检索返回 3 条结果 |
| 再发一次原问题 | 约 3 秒返回，答案和来源正确 | 确认 `load_knowledgebase` 执行，查询 Embedding 返回 HTTP 200，检索返回 3 条结果 |

**本轮未复现页面一直等待，原因仍未确认。** 两次原问题都答对，但只有第二次观察到检索调用。见[故障排查记录](troubleshooting.md#知识库会话一直显示等待)。


## 手工安装最终验收结论

范围为 OpenShift 4.22.22 上从 Bastion 手工安装 Merak AI Operator 0.3.0。知识库功能使用单独的 Ansible 依赖扩展及 MOI API 兼容服务。

| 分类 | 结论 |
| --- | --- |
| 已通过 | 全新手工安装、限定 Operator 监听范围、组件就绪、HTTP 健康检查、初始改密和浏览器登录通过。MaaS 多轮聊天和刷新后的会话可读；Markdown 批量上传、文本 PDF 与 DOCX 向量化通过；DOCX 问答实测成功调用检索并引用来源；单次任务到点自动触发、正确回复并自动结束。初始 HTTPS Route 访问通过，后续关闭 Route，改用 SSH 隧道访问。 |
| 原厂配置下重启失败 | 原 Chart 将 PVC 挂在 `/var/lib/postgresql`，Red Hat PostgreSQL 18 镜像实际写入 `/var/lib/pgsql/data/userdata`。实际数据目录在容器可写层，Pod 重建后重新初始化了 PostgreSQL，原聊天、知识库元数据、模型和 AI 伙伴记录不再可见，管理员也被重新初始化。原 PVC 的 UID 与绑定 PV 未变，Backend 健康检查已恢复；两者都不能证明数据被持久化。见[失败证据与根因](troubleshooting.md#postgresql-重启后数据丢失)。 |
| 迁移补救通过 | 同一 PostgreSQL 镜像在独立测试库中验证了正确挂载后能跨 Pod 重建读取测试行。数据丢失之后生成的逻辑备份通过归档校验与隔离恢复演练。随后使用命名空间内的临时派生镜像，将当前数据库实际数据目录改为原卷上的 `/var/lib/postgresql/userdata`，迁移并复用原 PVC。再次替换 PostgreSQL Pod 后，数据确实从卷读回，核心表行数和管理员记录校验值一致，Backend 恢复健康，迁移前设置的密码仍能通过 SSH 隧道登录。DOCX 原件已重新导入新私有知识库，向量化完成并写入 3 条索引。 |
| 尚未验证 | 厂商正式 Chart 修复后的全新安装与持久化回归；重建后重新配置 MaaS 模型和 AI 伙伴、绑定新知识库以及完整检索问答；厂商版本的下载权限和浏览器端下载；周期任务、完整应用级备份恢复及生产验收。 |

未找到原厂配置重启前的 PostgreSQL 备份。本地迁移保全的是切换前的当前数据库，原历史会话、模型和伙伴记录未恢复。单次隔离逻辑恢复也未覆盖原角色授权和完整应用接入。早期 Markdown 415 与会话持续等待的异常保留在故障记录中。

重启前按[实际数据目录检查](acceptance.md#重启前核对-postgresql-数据目录)确认 PostgreSQL 使用 PVC。现有卷及原 MOI 产物保留，公开文档只记录去敏结果。
