# 可选实验：文件存储与完整知识库链路

本扩展服务于**已按手工指南创建的 `merak-ai-agent/merak` 实例**，使用 Bastion 上的 Ansible 部署和配置依赖。它不是备用基础安装 Playbooks 对手工实例的接管，也不安装另一套 Merak。

已在 OpenShift 4.22.22、Operator 0.3.0 验证 Markdown 的上传、解析分块、768 维 Embedding、MatrixOne 存储、真实 Top-1 检索以及 UI 工具调用问答。**采用自建 MOI API 兼容服务，非原厂 MOI；不是生产支持方案。** 没有部署 RAGFlow，另见[其接入要求](ragflow-integration.md)。

如需替换为原厂服务，可使用[MatrixOrigin PoC 软件申请模板](matrixorigin-poc-request.md)，先确认兼容版本与部署许可。

## 1. 依赖与边界

| 组件 | 本实验方案 |
| --- | --- |
| 原始文件 | 现有 NooBaa，通过本 namespace 的专用 OBC 创建私有桶 |
| 解析/任务 API | 仓库自己的 `merak-moi-compat`，实现 Merak 所需的三个 MOI 接口 |
| Embedding | 借鉴 Dify 工程的 Ollama StatefulSet + 模型 PVC；CPU 运行 `nomic-embed-text`，768 维 |
| 查询 Embedding | 兼容服务的 OpenAI 格式接口，使用同一模型；入库加 `search_document:`，查询加 `search_query:` |
| 向量与文本 | 官方 MatrixOne 单机镜像，独立用户、角色、数据库和 20Gi PVC |
| 原应用 | 保留其 PostgreSQL、Redis、聊天模型和账号 |

需要已存在 `openshift-storage.noobaa.io` StorageClass、正常的默认 RWO 类，以及足够资源。新增 PVC 共 32Gi：MatrixOne 20Gi、模型 10Gi、任务产物 2Gi，另占对象存储容量。三个新服务 requests 合计 1.1 CPU/4.25Gi；limits 不代表实际占用或容量保证。镜像和 Ollama 模型均需外网下载，模型不打进本仓库。镜像 digest 固定；模型名称仍由 Ollama 注册表解析，本次没有承诺模型层的不可变版本锁定。

本方案仅主动修改本 namespace 的资源；OBC 对应的 ObjectBucket 等由平台 provisioner 自动创建。不安装 ODF、集群级数据库 Operator、SCC 或节点配置。新依赖无 Route，NetworkPolicy 仅允许同 namespace 的 Pod 入站。

## 2. Bastion 准备

先完成[手工安装](installation.md)，确认 kubeconfig 正确、新实例健康、私有 `MERAK_STATE_DIR` 仍在。配置阶段会在连接设置变化时短暂停止后端，等待 RWO 卷释放后恢复；请避开正在进行的会话。

在仓库根目录执行，工具只安装在 Bastion：

```bash
python3 -m venv "$HOME/.local/share/merak-ansible"
source "$HOME/.local/share/merak-ansible/bin/activate"
python -m pip install -r requirements.txt
ansible-galaxy collection install -r ansible/requirements.yml
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
oc whoami
oc whoami --show-server
oc get sc
oc get pods,pvc -n merak-ai-agent
```

这两个实验 Playbook 支持 `--syntax-check`；为避免误导性的 dry-run，它们拒绝 `--check`。它们只允许手工归属标记的 `merak-ai-agent`，不支持任意客户 namespace 或自动接管现有外部依赖。

## 3. 准备私有 profile

```bash
umask 077
test -n "$MERAK_STATE_DIR" && test -f "$MERAK_STATE_DIR/instance.yaml"
cp -n examples/knowledge-profile.yml "$MERAK_STATE_DIR/knowledge.local.yml"
chmod 600 "$MERAK_STATE_DIR/knowledge.local.yml"
vi "$MERAK_STATE_DIR/knowledge.local.yml"
```

填写真实 `merak_manual_state_dir`，并从 [MatrixOne 官方快速开始](https://github.com/matrixorigin/matrixone)确认**新数据库**的 bootstrap root 口令，写入私有 profile 的 `kb_initial_root_password`。不要填 Merak 产品密码、OpenShift 密码或其他数据库凭据。初始化会生成并持久化新的数据库 root 密码，创建专用应用用户/角色并只授予目标库权限，不沿用 bootstrap 口令。

新服务密钥持久化在 Bastion 仓库外的 `~/.local/state/merak-ai-openshift/knowledge/<cluster-uid>/merak-ai-agent/`；目录 700、文件 600。已有依赖 Secret 时丢失这些文件会被拒绝，不会静默重置密钥；不要删除 Secret 或 StatefulSet 来绕过检查。

## 4. 部署、配置和检查

```bash
cd ansible
ansible-playbook knowledge-dependencies.yml \
  -e @"$MERAK_STATE_DIR/knowledge.local.yml"
ansible-playbook configure-knowledge.yml \
  -e @"$MERAK_STATE_DIR/knowledge.local.yml"
oc get statefulsets,pods,pvc,obc -n merak-ai-agent
```

第一步创建专用 OBC、MatrixOne、Ollama、兼容服务、私有凭据及入站策略。第二步等待服务与模型 Ready，验证 SQL 和向量距离函数，连接 Merak，并刷新后端/调度器。不要因为模型正在下载而反复删除 PVC。

默认连接由本扩展写入 CR 支持的字段：

| 配置 | 值 |
| --- | --- |
| `MINIO_ENDPOINT` | OBC 的服务主机 + `:80`，NooBaa 已提供的集群内 HTTP listener |
| 两个 bucket 参数 | 本 OBC 的实际私有 bucket；不设置匿名公开策略 |
| `MO_HOST` / `MO_PORT` | `merak-matrixone` / `6001` |
| `MO_USER` / `MO_DB` | `sys:merak_kb:merak_kb_role` / `merak_knowledge` |
| `MOI_BASE_URL` | `http://merak-moi-compat:8080` |
| `EMBEDDING_MODEL` | `openai/nomic-embed-text` |
| `EMBEDDING_API_BASE` | `http://merak-moi-compat:8080/v1` |
| `KB_TABLE_NAME` | `knowledge_chunks` |

桶凭据和新服务密钥只在运行时读取，仍会进入上游 CR/Secret，须限制读取权限。连接更新前备份私有实例，更新后同步原 `instance.yaml`；不要重新运行 Template 生成密码。

**0.3.0 额外修复：**知识库任务模块读取 `REDIS_PASSWORD`，当前 Chart 只渲染 `REDIS_URL`。本扩展在本实例 `merak-app-secret` 中补上**已有 Redis 密码**，供既有 envFrom 使用，不修改 Redis 认证。这是实验补丁，升级或重装前要重新核对厂家 Chart；仅保存 CR 不足以记录该补丁。

Chart 未渲染 `MINIO_USE_SSL`，因此本实验复用了 Dify 工程的集群内 HTTP NooBaa 方式。没有关闭 TLS 校验，也没有把 HTTPS endpoint 当 HTTP 使用；浏览器到 Merak 仍为 HTTPS。要求内部端到端 TLS 的场景应先由厂家补齐 Chart，不能直接套用本实验。

现场重跑两个入口均为 changed=0，后端 Pod UID 与依赖密钥保持不变。重复执行应复用相同密钥和私有桶；连接配置未变时不重启后端。它不负责升级、卸载或数据恢复。失败后先看对应任务，不删除 namespace、CR 或 PVC；已停后端的异常中断需管理员核对配置后恢复本实例 replicas。

## 5. 上传与知识问答

1. 在产品“资源 → 知识库管理”创建自己的知识库，选择 MatrixOne；本实验建议关闭公开，仅用无敏感内容。
2. 准备 [Aurora 示例](../lab/fixtures/aurora-runbook.md)和[无关文档](../lab/fixtures/garden-notes.md)。早期 Markdown 验收通过产品的批量导入 API `POST /api/v1/files/import-files` 上传，再在 UI 验证状态。后续重新安装验收中，产品页面成功导入了文本 PDF，DOCX 也完成索引与检索问答。
3. 按下方 [Bastion 批量上传](#bastion-批量上传)操作。Merak 0.3.0 的 Swagger 将该接口的 `files` 显示为字符串输入，没有文件选择器。
4. 回到知识库文档列表，等待两份文档显示“已完成”；点击文档名，确认切片正文正确。单文件 `import-file` 只存原始文件，**不会启动向量化**，不能代替批量导入接口。
5. “团队 → 新建 AI 伙伴 → 新增数字员工”，配置已验证的聊天模型，在 Knowledge Bases 中添加该知识库。没有完成导入的空知识库可能不能作为可用资源选入。
6. 指令可写：“回答前必须调用 load_knowledgebase。只根据检索结果回答，并注明文件名；没有的信息明确说未提供。”
7. 问：“Aurora 演练的恢复窗口是多少分钟，交接暗号是什么？请注明来源文件名。”应出现已完成的 `load_knowledgebase` 工具调用，并回答 37 分钟、MAPLE-7318、`aurora-runbook.md`。
8. 再问负责人姓名；示例没有该信息，应明确未提供。本次现场通过，不能据此保证所有模型从不产生幻觉。

成功标准是文件在私有桶中可读、解析任务完成、数据库有真实向量、检索命中来源、聊天实际调用检索工具；仅页面可访问或仅返回 job ID 不算通过。

重新安装验收与失败案例见[版本与验证记录](versions.md#清理后重新手工安装与业务验收2026-12-03)和[故障排查](troubleshooting.md#markdown-批量导入返回-415)。

### Bastion 批量上传

在 Bastion 的一个终端启动后端端口转发，等待显示 `Forwarding from 127.0.0.1:18000 -> 8000`，并保持该终端运行。

```bash
oc port-forward --address=127.0.0.1 -n merak-ai-agent svc/merak-backend 18000:8000
```

在 Bastion 的另一个 Bash 终端进入仓库根目录。把 `KB_ID` 替换为私有测试知识库的 UUID。使用当前 Merak 产品账号登录响应里的 `access_token`，在提示时粘贴 Token 本身。

```bash
cd ~/merak-ai-openshift
curl --noproxy '*' -fsS --max-time 5 http://127.0.0.1:18000/health

KB_ID='<测试知识库 UUID>'
read -r -s -p 'Merak access_token: ' MERAK_TOKEN
printf '\n'
printf 'Authorization: Bearer %s\n' "$MERAK_TOKEN" | \
  curl --noproxy '*' -sS --max-time 60 -H @- \
    -F "knowledgebase_id=$KB_ID" \
    -F 'files=@lab/fixtures/aurora-runbook.md;filename=aurora-runbook.md;type=text/markdown' \
    -F 'files=@lab/fixtures/garden-notes.md;filename=garden-notes.md;type=text/markdown' \
    -w '\nMerak 上传 HTTP %{http_code}\n' \
    http://127.0.0.1:18000/api/v1/files/import-files
unset MERAK_TOKEN
```

健康检查应返回 `{"status":"healthy"}`；若失败，先恢复转发再上传。批量上传预期 HTTP 201，两条文件记录共享一个非空 `job_id`。验收时 MOI 返回 200，两份文件都从 `pending` 变为 `completed`。不要公开 Token 或完整上传响应。

## 6. 当前限制

- 兼容服务只实现 Merak 所需协议子集，不提供原厂 MOI UI、工作流平台或服务支持。它只访问配置中的本地 embedder，不跟随上游请求中硬编码的外部 EmbedNode 地址。
- 代码支持 UTF-8 TXT/MD、文本 PDF、DOCX；历史验收通过 Markdown；重新安装验收通过文本 PDF 上传和索引，以及 DOCX 上传、索引和检索问答。无 OCR；扫描件、加密 PDF、超过 100 页 PDF、单文件超过 10MiB 或一次超过四个文件会被拒绝或明确失败。
- 单进程串行处理，任务/产物存 PVC，最多 128 个任务；未做 HA、队列恢复或自动归档。重启时将未完成任务标为失败，需重新提交；这不是备份恢复机制。
- 文件详情的直接 URL 指向内部对象存储，浏览器不能直接访问该内部域名。文件访问控制和下载体验尚未达到生产验收要求；本实验只放合成数据，详细现场问题私有保留。
- 更换 Embedding 模型或模型版本应重建索引；相同维度不等于向量空间相同。

原厂接口参照：[MOI 原子能力 API](https://docs.matrixorigin.cn/moi/zh/4.0/develop/workflow-api/automic_api.html)。此处是独立兼容实现，不声称由 MatrixOrigin 或软通提供或认证。
