# 向 MatrixOrigin 申请原厂 MOI PoC 软件资源

以下为可编辑的沟通模板，尚未代用户发送，不包含环境凭据。申请重点是 MOI 私有化部署包和评估许可；MatrixOne 数据库与 MOI 平台是不同交付物，数据库镜像或 SDK 不能替代 MOI。

> 我们正在开展 Merak AI 与 OpenShift 的联合方案验证。Merak Operator 为 0.3.0，目标平台 OpenShift 4.22 / Linux amd64，优先 CPU 部署。
>
> 已通过 MatrixOne、自建 MOI API 兼容服务和真实 Embedding 验证文档上传、解析、向量化、检索及知识问答。希望替换为原厂 MOI，完成正式产品集成验证，请协助提供以下资源和支持。

1. **MOI 私有化 PoC 部署包与评估许可**：可获取的版本、镜像/仓库权限、评估期限、功能范围、许可与支持条件；明确是否需要额外商业授权。
2. **完整部署资料**：Helm/Kubernetes 清单或其他部署文档、所有依赖镜像及版本、CPU/内存/持久存储要求、初始化和健康检查。若目前仅有 Compose，也请提供完整配置与持久化目录；我方可整理 Ansible/OpenShift 部署。
3. **当前 Merak 调用的接口兼容性**：请推荐匹配的 MOI/MatrixOne 版本，并提供认证、请求/响应、异步失败状态及结果 ZIP schema：
   - `POST /v1/genai/pipeline`
   - `GET /v1/genai/jobs/{job_id}`
   - `GET /byoa/api/v1/explore/volumes/any/files/{file_id}/raws`
4. **OpenShift 适配**：是否支持非 root/任意 UID，是否有特殊 SCC、节点参数或集群级 Operator 要求；能否接入现有 NooBaa/S3，具体需要哪些 bucket 操作权限。
5. **模型一致性**：能否统一指定文档入库和查询的 Embedding endpoint、模型版本、维度和预处理；支持已有 CPU 模型服务。请与软通共同确认 Merak 客户端 EmbedNode 参数是否需要修改。
6. **联合对接**：安排 MatrixOrigin、Merak 产品方和我方的技术沟通，确定版本组合、部署责任、问题归属、验收文档与下一步时间安排。

提交前填写本单位联系人和实际项目目标。第一轮无需发送 kubeconfig、SSH、集群管理员口令、模型 Key 或原始私有配置；需要技术诊断时再按双方认可的渠道提供去敏证据。

接口依据：[MOI 原子能力 API 文档](https://docs.matrixorigin.cn/moi/zh/4.0/develop/workflow-api/automic_api.html)。当前接口路径来自该版本文档和已检查的 Merak 客户端，不能直接假定最新 MOI 与之兼容。
