# RAGFlow 接入要求：待集成方案

这是与当前验证链路分开的技术要求，不是已部署或已支持的功能。当前 Merak 0.3.0 运行时代码中的知识库 Client/Engine 只实现 MatrixOne 配置；数据库类型枚举里有其他名字不等于已有对应 backend。用户已选择继续当前兼容链路，同时保留此替代方案的评估。

## 1. 先由产品方明确接入层

需要软通提供支持 RAGFlow 的 Merak 版本、镜像/Chart、支持的 RAGFlow 版本及配置说明，或明确计划开发以下接口：

| 层次 | 所需工作 |
| --- | --- |
| 知识库资源 | 创建/更新/删除 RAGFlow Dataset，持久化 dataset ID、endpoint、私有凭据；支持前后端选择 |
| 文件 | 上传、启动解析、轮询状态、失败重试、删除和鉴权下载；保持 Merak 文件记录一致 |
| 检索 | 将知识库查询转到 RAGFlow retrieval API，返回正文、文件名、分块 ID 和引用信息 |
| AI 伙伴 | Knowledge Bases 绑定 RAGFlow 知识库后，现有检索工具能正确分派到对应 backend |
| 安全与迁移 | Token 加密/Secret 引用、用户/租户边界、删除权限、旧索引迁移或重建 |

另一种较浅的接法是将 RAGFlow Chat Assistant 的 OpenAI 兼容接口注册为 Merak 模型。该方案可以承载问答，但**不能被当作 Merak 原生知识库列表、上传、解析、引用和权限已经接通**。

[RAGFlow HTTP API](https://ragflow.io/docs/http_api_reference)对 Dataset、文档解析、检索和聊天提供接口。不同版本有 API 变更，例如 1.0 移除了部分 0.x 聊天路径别名，必须按所选版本实现并测试，不能复制旧路径直接承诺兼容。

## 2. OpenShift 部署要求

借鉴 Dify 工程的做法：由原生 Ansible Playbooks/Roles 编排，资源限制在获授权 namespace；固定镜像版本/digest、生成仓库外私有配置、使用动态 PVC、独立服务账号及最小权限，避免修改节点或共享 SCC。

- 固定 RAGFlow 版本与文档引擎，再确定依赖组合。原厂部署包含元数据库、文档/向量引擎、对象存储、缓存；当前 1.0 Go 部署还需核对 NATS、Kvrocks、ClickHouse 等实际启用的服务，不能把旧版 Redis/MySQL 清单当成全版本通用清单。
- 对象存储评估复用已有 NooBaa，但分配独立桶和凭据，验证 RAGFlow 的桶创建/权限行为；不复用其他项目的桶或账号。
- Embedding 可评估复用本 namespace 的独立服务；入库和查询必须使用相同模型、版本和预处理。切换到 RAGFlow 后需要重建向量索引，不直接搬运 MatrixOne 向量字符串。
- Elasticsearch 需核对 mmap/节点参数；不能为实验擅自修改所有节点。Infinity 等替代引擎应按选定版本的官方支持与资源需求评估。
- 验证任意 UID、卷目录权限、启动迁移、模型下载、CPU 指令集、健康探针和 RWO 卷更新；不默认授予 privileged 或 anyuid。
- 依赖默认仅 ClusterIP；先完成初始账号处理、鉴权与文件访问验证，再决定是否开放 UI Route。

资源规划从[官方 Quickstart](https://ragflow.io/docs/quickstart)和[配置说明](https://ragflow.io/docs/configurations)中所选版本的要求起步；不将 CPU 模式理解为不需要模型内存、文档引擎或持久存储。

## 3. 验收必须经过 Merak 入口

使用带唯一事实的合成文档，完成 Merak 上传 → RAGFlow 解析 → 真实向量索引 → Merak 检索工具 → 文档事实与来源引用。另测：无关文档、资料缺失时拒绝编造、更新/删除后的检索一致性、跨用户权限、无 Token 文件下载、服务重启后的数据及任务状态。

直接登录 RAGFlow 自身完成问答，只能证明 RAGFlow 工作；不能替代上述 Merak 集成验收。当前没有部署 RAGFlow，也没有修改厂家 Merak 镜像来声称内置支持。
