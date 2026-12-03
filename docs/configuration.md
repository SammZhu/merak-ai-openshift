# 配置说明

## 默认手工方法

从 `examples/manual/instance-template.yaml` 生成仓库外的私有 `instance.yaml`，再在该私有文件中调整 `objects` 处理后得到的 CR spec（`oc process` 默认输出为 List，CR 在 items 中）。不要改公开模板保存真实服务参数，不要重复生成已有数据库的密码。详细步骤见[手工安装](installation.md)。

手工方法的三个密码直接保存在该私有 YAML 中，不使用下面 Ansible 的三文件状态格式。公开模板和 Ansible 使用相同基础配置和固定镜像 digest，但归属标记不同。

## 备用 Ansible 参数

以下参数表、profile、Vault 和三文件状态目录仅属于[备用 Ansible 方法](ansible-installation.md)，不是手工安装的额外前置步骤。

所有 Ansible 命令使用同一个外部 profile。`examples/profile.yml` 是非敏感模板，不是实际环境配置。

| 参数 | 默认值 / 行为 |
| --- | --- |
| `merak_namespace` | `merak-ai-agent`，必须是本工作流新建的独立 namespace |
| `merak_instance` | `merak`，同时用作 `fullnameOverride`，不要对已有安装改名 |
| `merak_kubeconfig` | 单文件 `$KUBECONFIG`，未设置时为 `~/.kube/config` |
| `merak_context` | 未指定，使用 kubeconfig 当前 context；可在外部 profile 指定 |
| `merak_approve_installplan` | false；只有显式 true 才批准检查过的 0.3.0 计划 |
| `merak_admin_password_changed` | false；人工完成产品初始账号处理后才改为 true |
| `merak_state_base` | `~/.local/state/merak-ai-openshift`，必须是仓库外绝对路径 |
| `merak_postgres_storage` | 20Gi |
| `merak_redis_storage` | 5Gi |
| `merak_skill_storage` | 10Gi |
| `merak_operator_resources` | requests 100m/128Mi，limits 500m/512Mi |
| `merak_app_config` | 只覆盖已知非敏感业务键，合并安全基础默认值 |
| `merak_app_secret_overrides` | 外部服务的五个已知键，仅通过仓库外 Vault 文件提供 |

CSV、通道、包和官方目录在此工作流中固定为 `merak-ai-agent.v0.3.0`、`alpha`、`merak-ai-agent`、`openshift-marketplace/certified-operators`。不要直接改成未知版本绕过预检；应先检查 Bundle、镜像、CRD 和升级图，再适配仓库。

## 存储约束

上游 Chart 的三个 PVC 没有提供 `storageClassName` values。因而本项目不提供看似有效却不会被模板使用的 `merak_storage_class` 参数。必须由集群管理员预先提供一个可用的默认 StorageClass；不要为这个应用自动改集群默认类。

改变已有 PVC 请求容量可能失败，扩容能力由存储类与上游控制器决定；缩容、PVC 改类及数据库迁移不支持。首次运行前确定容量。

## 私有状态与密码

安装时为 PostgreSQL、Redis 和应用 JWT 签名分别生成密码/密钥，持久化在：

```text
<merak_state_base>/<kube-system namespace UID>/<merak_namespace>/<merak_instance>/
  postgres.password
  redis.password
  jwt.secret
```

这些是用户运行时生成的数据，不是 GitHub 分发内容。文件权限为 600、叶目录 700；上级用户目录的权限由系统管理。状态按集群 UID 隔离。若实例已存在而任一文件丢失，安装器会停止，不静默生成新密码。

`no_log` 和 `diff: false` 隐藏 Ansible 中的敏感结果，但**不能改变上游 CR 的存储方式**：当前 Chart 从 CR spec 接收秘密，控制器还会把渲染结果放入 CR status。能读该 CR/Secret 的用户可能读取凭据。应限制 RBAC，不要公开导出整个 CR、Secret、Helm release 或全量诊断包。现阶段没有声称实现原生 existingSecret/External Secrets 集成。

不要把实际 profile、Vault、kubeconfig 或私有状态提交 Git。换机器部署同一实例时，安全恢复原状态；不要在另一台控制端并发运行。

## 外部服务与未实现的配置

默认配置将对象存储设为 `localhost:9000` 占位，MatrixOne/MOI/Embedding 设置为空。不会自动安装这些服务，也不会复用厂家开发网络地址。文件功能可能因此不可用。

`merak_app_config` 只允许 Chart 实际渲染的键：

```yaml
merak_app_config:
  MINIO_ENDPOINT: object-store.example.invalid:9000
  MINIO_KNOWLEDGE_BASE_BUCKET: knowledge-files
  MINIO_GENERATED_FILE_BUCKET: generated-files
```

以上是不可连接的示意域名，必须用已验证的服务替换。**上游没有渲染 `MINIO_USE_SSL`**，不能凭以上示例连接 HTTPS S3。不要把 HTTPS 服务当 HTTP 使用，也不要关闭证书校验。NooBaa/HTTPS 适配需要厂家 Chart 支持，或另行审查并维护 Operator/Chart 修改；本仓库尚未实现。

其余已知键见 Role defaults 的 `merak_base_app_config`。未知键会报错；不会让用户误以为传入任意环境变量就能生效。

外部服务秘密仅接受 `MINIO_ACCESS_KEY`、`MINIO_SECRET_KEY`、`MO_PASSWORD`、`MOI_KEY`、`EMBEDDING_API_KEY`。例如在仓库外建立 Vault 文件：

```bash
ansible-vault create "$HOME/.config/merak-ai-openshift/services.vault.yml"
```

在 Vault 编辑器中按下面的结构填写自己的秘密（占位值不要直接执行）：

```yaml
merak_app_secret_overrides:
  MINIO_ACCESS_KEY: REPLACE_LOCALLY
  MINIO_SECRET_KEY: REPLACE_LOCALLY
```

安装时额外传入，后续重跑安装必须继续传入同一文件，否则会用默认占位设置覆盖外部服务凭据：

```bash
# 在 ansible/ 目录
ansible-playbook install.yml \
  -e @"$HOME/.config/merak-ai-openshift/profile.yml" \
  -e @"$HOME/.config/merak-ai-openshift/services.vault.yml" \
  --ask-vault-pass -e merak_approve_installplan=true
```

聊天模型不通过本模板的任意 `app.config` 键自动配置。应按产品支持的模型管理入口填写兼容 Base URL、模型 ID 和用户自己的 Key，并按验收文档测试。本项目不保存或自动调用用户的外部模型 Key。

## 镜像与模板限制

控制器固定为已审阅 CSV 的 digest。四类业务镜像（Scheduler 复用 Backend）使用 `tag@sha256:digest`，digest 取自同一 CSV 的 relatedImages；tag 部分用于匹配当前 Chart 拼接格式。

`imagePullSecrets` 虽出现在上游 values，但没有被实际 Pod 模板引用。本项目不提供一个无效的同名参数；私有仓库拉取必须由管理员使用受支持的集群/ServiceAccount 配置解决。不要直接修改渲染后的 Deployment 当作持久方案，下一次 Helm reconciliation 可能覆盖它。

同理，上游 `web.ingress` 不产生资源，公网入口由独立 `expose.yml` 管理。此项目不修改全局路由器、DNS 或证书。

## 可选知识库实验

[知识库扩展](knowledge-lab.md)提供已有 NooBaa 场景下的专用私有桶、CPU Embedding、MatrixOne 与自建 MOI API 兼容服务的 Ansible 部署和配置。它仅支持已手工创建的独立验证实例，不是通用客户依赖安装器。HTTPS S3 的 Chart 限制仍然存在；该实验只验证集群内 HTTP NooBaa，不表示 HTTPS 适配已完成。Redis 任务密码字段的额外补丁和文件下载限制也必须按实验文档处理。
