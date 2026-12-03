# 维护与本地验证

先阅读 README 和 `docs/installation.md`。用户复制的命令、目录位置和实际 Playbook 同样属于交付内容，不能只检查 YAML 语法。

在 Python 虚拟环境安装根目录 `requirements.txt`、`tests/requirements-knowledge.txt`，并通过 ansible-galaxy 安装 `ansible/requirements.yml` 后，从项目根目录运行：

```bash
python -m unittest discover -s tests -v
```

测试不连接集群，不读取真实 kubeconfig，不审批真实计划。覆盖所有 Playbook 语法与无凭据 check mode、非法作用域/版本、真实 Ansible 模板渲染、外来/扩展 InstallPlan 拒绝、文档相对链接和安装入口存在性，以及历史环境材料误入检查。隔离的模拟 Kubernetes collection 还会实际执行 Role 的安装、重跑和状态丢失失败路径，检查不创建 Route、密码不漂移、不在输出中泄露。模拟结果不能代替安全审查、真实集群安装或产品验收。

发布前人工从 README 顺序审查安装指南中的命令；先检查默认手工指南与 examples/manual/ 的资源、名称和模板参数一致，再检查备用 Ansible profile 在每个阶段一致，`cd ansible` 后的路径正确，初始账号/Route 步骤没有跳过，Vault 文件在重跑安装时仍有传入。新增参数需同步 defaults、示例、配置文档和验收说明。

更换目标版本前，检查认证 Bundle 的 CSV、CRD、权限、关联镜像、运行时 Chart 和实际 FBC 升级图。不要仅替换版本字符串。新集群验证应记录：版本、预检结果、计划归属、安装/同配置重跑结果、控制器日志中的监听范围、PVC、健康接口、初始账号、HTTPS 和各项业务功能；仅保存去敏摘要。

用户明确指定手工安装为默认入口，Ansible Playbooks/Roles 保留为备用。新增自动化仍默认采用原生 Ansible。Python 可以用于离线测试和必要的底层健康请求，不能替代原生工作流；不要再引入全流程脚本加一层 Playbook 的入口。升级、卸载、备份恢复等未实现内容必须继续清楚标注。

知识库实验新增 MOI 协议子集、鉴权、非法路径/远程 URL 拒绝、真实文本到 ZIP 的契约、上游推理失败及重启任务状态测试。单元测试中的 Embedding HTTP 响应为模拟，不代表真实推理；现场证据必须另外记录真实模型维度、SQL 检索、UI 工具调用及文档事实。两个实验 Playbook 另做语法检查、错误作用域拒绝和现场重跑；它们显式拒绝 check mode，不能归入上文五个基础入口的 check-mode 结论。
