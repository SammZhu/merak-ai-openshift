# Merak AI on OpenShift

面向**已经拥有 OpenShift 集群**的用户，提供可以逐步执行的 **手工安装指南**。默认使用 `oc`、YAML 和控制台检查；**Ansible 作为备用方法**。无需 RHDP、GitOps、OpenShift AI、Helm 或 Operator SDK，不创建集群。

目标：**OpenShift 4.22、Merak Operator 0.3.0、在线安装、Linux amd64、独立命名空间**。本仓库是第三方部署辅助资料，不是 Isoftstone 或 Red Hat 官方安装器，也不提供产品许可证。

## 默认入口：手工安装

**[从第 1 步开始安装](docs/installation.md)**，所有集群命令都在能访问 API 的 Linux Bastion 上执行。

流程：

1. 检查集群、默认存储和已有控制器，避免与其他安装冲突。
2. 确认 OperatorHub 的 0.3.0，创建独立 namespace 与 OperatorGroup。
3. 创建 Manual Subscription，审阅并批准准确的 InstallPlan。
4. 验证控制器实际只监听目标 namespace。
5. 在仓库外生成一次私有实例配置，创建 MerakAIAgent。
6. 等待组件与 PVC 就绪，检查后端健康。
7. 首次登录并处理厂家初始账号，单独创建 HTTPS Route。
8. 分开验收基础部署与模型、知识库、文件等业务功能。

[手工 YAML 示例](examples/manual/)不含实际密码。OpenShift Template 通过 `oc process --local` 在用户自己的 Bastion 生成私有配置，不需要安装 Ansible。**不要将生成结果提交 Git，也不要重复生成密码。**

## 备用：Ansible

[Ansible 安装说明](docs/ansible-installation.md)保留原生 Playbooks/Roles，包括预检、准确计划审批、私有凭据持久化、实例、Route 和验证。**不要用备用基础安装 Playbooks 接管手工实例**；二者的归属标记和私有状态格式不同。新增的知识库实验 Playbooks 是专门面向手工实例的可选扩展，见下方入口。

## 范围与验证状态

- 默认配置仅用于基础启动：清空厂家开发服务地址；没有预填可用的对象存储、Embedding 或聊天模型；安装后可按[模型与聊天指南](docs/model-chat.md)配置自己的模型。
- 页面能访问不代表这些业务可用。初始产品身份由厂家提供；已验证自身用户改密 API，UI 改密流程未验证。
- 可选知识库实验已验证 Markdown 导入、文本 PDF 上传与索引，以及 DOCX 经 Embedding/MatrixOne 的检索和 UI 问答；采用自建 MOI API 兼容服务，非原厂 MOI。文件安全与生产验收仍有限制。
- 历史现场证据是 0.1.0 在 OpenShift 4.22.17 手工安装后五类组件及 HTTPS 页面可用。0.3.0 引用相同控制器 digest。
- 2026-12-03 已在 OpenShift 4.22.22 完成 0.3.0 全新手工基础安装和清理后的复验，改密、浏览器 HTTPS 登录和多轮聊天均通过；通过项、失败项及后续迁移以[手工安装最终验收结论](docs/versions.md#手工安装最终验收结论)为准。备用基础安装 Ansible 仅通过离线测试，尚未完成真实新集群安装验收；知识库扩展另有现场记录。

**已知持久化缺陷：** 当前验收的 Merak 0.3.0 Chart 和 PostgreSQL 镜像组合存在[数据目录与 PVC 挂载不匹配](docs/troubleshooting.md#postgresql-重启后数据丢失)。在修复并通过重验前，勿在需要保留数据的实例上替换 PostgreSQL Pod；启用业务前先做[数据目录检查](docs/acceptance.md#重启前核对-postgresql-数据目录)。

## 文档导航

| 内容 | 入口 |
| --- | --- |
| 默认：每一步手工命令与预期结果 | [手工安装](docs/installation.md) |
| 备用：Ansible 安装与重试 | [Ansible 安装](docs/ansible-installation.md) |
| 实例配置、存储与秘密处理 | [配置说明](docs/configuration.md) |
| 可选：知识库依赖与完整链路实验（Ansible） | [知识库实验](docs/knowledge-lab.md) |
| 后续 RAGFlow 接入要求（未部署） | [RAGFlow 评估](docs/ragflow-integration.md) |
| 配置模型 API、创建伙伴与聊天验证 | [模型与聊天](docs/model-chat.md) |
| 基础与业务功能验收 | [验收说明](docs/acceptance.md) |
| OLM、镜像、PVC、OOM、Route | [故障排查](docs/troubleshooting.md) |
| 权限、凭据与公开发布边界 | [安全说明](SECURITY.md) |
| 版本比较、现场验证边界 | [验证记录](docs/versions.md) |
| 本地测试和入口一致性检查 | [维护说明](CONTRIBUTING.md) |

OLM 会安装上游 CRD 和集群级 RBAC。`WATCH_NAMESPACE` 只限制监听，不缩减集群级权限。**已有其他 Merak 控制器时，先检查其实际日志；不要只看 OperatorGroup 就开始第二套安装。** 升级、卸载、迁移和恢复暂不覆盖。
